package org.babelquill.mobile.core

import java.io.IOException
import java.io.InputStream
import java.nio.ByteBuffer
import java.nio.channels.FileChannel
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.nio.file.NoSuchFileException
import java.nio.file.Path
import java.nio.file.StandardCopyOption.ATOMIC_MOVE
import java.nio.file.StandardCopyOption.REPLACE_EXISTING
import java.nio.file.StandardOpenOption.CREATE_NEW
import java.nio.file.StandardOpenOption.WRITE
import java.nio.file.attribute.BasicFileAttributes
import java.security.MessageDigest
import java.util.concurrent.atomic.AtomicReference

/** An application-pinned artifact, never constructed from document-provider metadata. */
data class ModelSpec(val fileName: String, val sizeBytes: Long, val sha256: String) {
    init {
        require(sizeBytes > 0 && sha256.matches(Regex("[a-f0-9]{64}")))
    }
}

val HY_MT3_MOBILE_MODEL = ModelSpec(
    "Hy-MT3-1.8B-Q4_K_M.gguf",
    1_348_432_160L,
    "bae6e591103654ff43ef0de7d1492f6e6df1f955505f6bb2cc52e86fc399a942",
)

enum class ModelPresence { MISSING, VERIFIED, INVALID }

enum class ModelImportError { WRONG_SIZE, WRONG_HASH, CANCELLED, NO_SPACE, ACCESS_DENIED, SOURCE_IO, STORAGE_IO }

class ModelImportException(val reason: ModelImportError, cause: Throwable? = null) : IOException(reason.name, cause)

/** A cancellation request and the decision to activate are mutually exclusive. */
class ImportCancellation {
    private enum class Phase { COPYING, CANCELLED, COMMITTING }
    private val phase = AtomicReference(Phase.COPYING)

    fun cancel(): Boolean = phase.compareAndSet(Phase.COPYING, Phase.CANCELLED)

    internal fun check() {
        if (phase.get() == Phase.CANCELLED) throw ModelImportException(ModelImportError.CANCELLED)
    }

    internal fun beginCommit() {
        if (!phase.compareAndSet(Phase.COPYING, Phase.COMMITTING)) {
            check()
            error("Import cancellation token already used")
        }
    }
}

/** Owns one slot in an app-private directory. Use one instance on a dedicated worker. */
class ModelStore(
    private val directory: Path,
    private val spec: ModelSpec,
    private val availableBytes: (Path) -> Long = { Files.getFileStore(it).usableSpace },
    private val atomicMove: (Path, Path) -> Unit = { from, to ->
        Files.move(from, to, ATOMIC_MOVE, REPLACE_EXISTING)
    },
) : ModelStorage {
    private val active = directory.resolve("${spec.sha256}.gguf")
    private val partial = directory.resolve("incoming.part")

    /** Abandoned staging data is never activated. Recheck the private file after process restart. */
    @Synchronized
    override fun recover(): ModelPresence {
        Files.deleteIfExists(partial)
        val attributes = try {
            Files.readAttributes(active, BasicFileAttributes::class.java, NOFOLLOW_LINKS)
        } catch (_: NoSuchFileException) {
            return ModelPresence.MISSING
        }
        if (!attributes.isRegularFile || attributes.size() != spec.sizeBytes) return ModelPresence.INVALID
        val result = try {
            Files.newInputStream(active, NOFOLLOW_LINKS).use { fingerprint(it) }
        } catch (error: ModelImportException) {
            if (error.reason == ModelImportError.WRONG_SIZE) return ModelPresence.INVALID
            throw error
        }
        return if (result == spec.sha256) ModelPresence.VERIFIED else ModelPresence.INVALID
    }

    @Synchronized
    override fun importModel(open: () -> InputStream, cancellation: ImportCancellation, progress: (Long) -> Unit) {
        try {
            cancellation.check()
            Files.createDirectories(directory)
            Files.deleteIfExists(partial)
            checkSpace(spec.sizeBytes)
            progress(0)
            cancellation.check()
            withSource(open, cancellation) { input ->
                FileChannel.open(partial, WRITE, CREATE_NEW).use { output ->
                    var nextSpaceProbe = 0L
                    val fingerprint = fingerprint(input, cancellation) { buffer, count, copied ->
                        if (copied >= nextSpaceProbe) {
                            checkSpace(spec.sizeBytes - copied)
                            nextSpaceProbe = copied + SPACE_PROBE_INTERVAL
                        }
                        val bytes = ByteBuffer.wrap(buffer, 0, count)
                        while (bytes.hasRemaining()) output.write(bytes)
                        progress(copied + count)
                    }
                    if (fingerprint != spec.sha256) throw ModelImportException(ModelImportError.WRONG_HASH)
                    cancellation.check()
                    output.force(true)
                }
            }
            cancellation.beginCommit()
            // No copy/delete fallback: a failed atomic move must leave the previous slot intact.
            atomicMove(partial, active)
        } catch (error: Exception) {
            val failure = when (error) {
                is ModelImportException -> error
                is IOException, is SecurityException -> ModelImportException(storageError(error), error)
                else -> error
            }
            try {
                Files.deleteIfExists(partial)
            } catch (cleanup: Exception) {
                // Leave the orphan for the next recovery if the filesystem refuses cleanup.
                failure.addSuppressed(cleanup)
            }
            throw failure
        }
    }

    @Synchronized
    override fun remove() {
        // A staging cleanup failure must not block an explicit removal of the active copy.
        Files.deleteIfExists(active)
        Files.deleteIfExists(partial)
    }

    private fun checkSpace(needed: Long) {
        if (availableBytes(directory) < needed) throw ModelImportException(ModelImportError.NO_SPACE)
    }

    private fun storageError(error: Exception): ModelImportError {
        val full = generateSequence<Throwable>(error) { it.cause }.any {
            val message = it.message.orEmpty()
            "ENOSPC" in message || "No space left on device" in message || "EDQUOT" in message
        }
        return if (full || (runCatching { availableBytes(directory) }.getOrNull() == 0L)) {
            ModelImportError.NO_SPACE
        } else ModelImportError.STORAGE_IO
    }

    private fun <T> withSource(open: () -> InputStream, cancellation: ImportCancellation, action: (InputStream) -> T): T {
        val input = sourceOperation(cancellation, open)
        var failure: Throwable? = null
        try {
            return action(input)
        } catch (error: Throwable) {
            failure = error
            throw error
        } finally {
            try {
                sourceOperation(cancellation) { input.close() }
            } catch (closeError: Exception) {
                if (failure == null) throw closeError else failure.addSuppressed(closeError)
            }
        }
    }

    private fun <T> sourceOperation(cancellation: ImportCancellation, action: () -> T): T = try {
        action()
    } catch (error: SecurityException) {
        cancellation.check()
        throw ModelImportException(ModelImportError.ACCESS_DENIED, error)
    } catch (error: IOException) {
        cancellation.check()
        throw ModelImportException(ModelImportError.SOURCE_IO, error)
    }

    private fun fingerprint(
        input: InputStream,
        cancellation: ImportCancellation? = null,
        consume: (ByteArray, Int, Long) -> Unit = { _, _, _ -> },
    ): String {
        val digest = MessageDigest.getInstance("SHA-256")
        val buffer = ByteArray(64 * 1024)
        var copied = 0L
        while (true) {
            cancellation?.check()
            val remaining = spec.sizeBytes - copied
            // At most one byte past the expected end, never writing the excess.
            val length = if (remaining < buffer.size) remaining.toInt() + 1 else buffer.size
            val count = if (cancellation == null) input.read(buffer, 0, length) else {
                sourceOperation(cancellation) { input.read(buffer, 0, length) }
            }
            cancellation?.check()
            if (count < 0) break
            if (count == 0) throw ModelImportException(ModelImportError.SOURCE_IO)
            if (count > remaining) throw ModelImportException(ModelImportError.WRONG_SIZE)
            consume(buffer, count, copied)
            digest.update(buffer, 0, count)
            copied += count
        }
        if (copied != spec.sizeBytes) throw ModelImportException(ModelImportError.WRONG_SIZE)
        return digest.digest().toHexString()
    }

    private companion object {
        const val SPACE_PROBE_INTERVAL = 4L * 1024 * 1024
    }
}
