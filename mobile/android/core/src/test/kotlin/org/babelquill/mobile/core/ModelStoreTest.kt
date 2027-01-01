package org.babelquill.mobile.core

import java.io.ByteArrayInputStream
import java.io.IOException
import java.io.InputStream
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.Path
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class ModelStoreTest {
    @get:Rule val folder = TemporaryFolder()

    private val payload = "GGUF synthetic weights".encodeToByteArray()
    private val profile = ModelSpec("synthetic.gguf", payload.size.toLong(), sha256(payload))
    private val root: Path get() = folder.root.toPath()
    private val active: Path get() = root.resolve(profile.sha256 + ".gguf")
    private val partial: Path get() = root.resolve("incoming.part")

    private fun store() = ModelStore(root, profile, availableBytes = { Long.MAX_VALUE })

    @Test
    fun installsViaBoundedReadsWithMonotonicProgressAndRemovesOnlyPrivateCopy() {
        val data = ByteArray(150_000) { (it % 251).toByte() }
        val spec = ModelSpec("test.gguf", data.size.toLong(), sha256(data))
        val original = root.resolve("original.gguf")
        Files.write(original, data)
        val store = ModelStore(root, spec, availableBytes = { Long.MAX_VALUE })
        val samples = mutableListOf<Long>()
        var largestRead = 0
        val source = object : ByteArrayInputStream(Files.readAllBytes(original)) {
            override fun read(b: ByteArray, off: Int, len: Int): Int {
                largestRead = maxOf(largestRead, len)
                return super.read(b, off, len)
            }
        }
        assertEquals(ModelPresence.MISSING, store.recover())
        store.importModel({ source }, ImportCancellation()) { samples += it }
        assertEquals(ModelPresence.VERIFIED, store.recover())
        assertTrue(largestRead in 1..64 * 1024)
        assertEquals(0L, samples.first())
        assertEquals(data.size.toLong(), samples.last())
        assertTrue(samples.zipWithNext().all { (a, b) -> a < b })
        assertArrayEquals(data, Files.readAllBytes(root.resolve(spec.sha256 + ".gguf")))
        assertFalse(Files.exists(partial))
        store.remove()
        assertEquals(ModelPresence.MISSING, store.recover())
        assertArrayEquals(data, Files.readAllBytes(original))
    }

    @Test
    fun wrongLengthAndHashNeverReplaceValidatedFile() {
        val store = store()
        store.importModel({ payload.inputStream() }, ImportCancellation())
        val cases = listOf(
            payload.copyOf(1) to ModelImportError.WRONG_SIZE,
            payload + 0.toByte() to ModelImportError.WRONG_SIZE,
            payload.copyOf().apply { this[lastIndex] = 0 } to ModelImportError.WRONG_HASH,
        )
        for ((bytes, reason) in cases) {
            val error = assertThrows(ModelImportException::class.java) {
                store.importModel({ bytes.inputStream() }, ImportCancellation())
            }
            assertEquals(reason, error.reason)
            assertOldModelIntact(store)
        }
    }

    @Test
    fun cancellationBeforeAtomicMoveKeepsOldFileAndRemovesTemporaryFile() {
        val store = store()
        store.importModel({ payload.inputStream() }, ImportCancellation())
        val token = ImportCancellation()
        var closed = false
        val source = object : ByteArrayInputStream(payload) {
            override fun close() { closed = true }
        }
        val error = assertThrows(ModelImportException::class.java) {
            store.importModel({ source }, token) { if (it == payload.size.toLong()) assertTrue(token.cancel()) }
        }
        assertEquals(ModelImportError.CANCELLED, error.reason)
        assertTrue(closed)
        assertOldModelIntact(store)
    }

    @Test
    fun cancellationBetweenChunksDoesNotReadTheRestOfTheSource() {
        val token = ImportCancellation()
        val source = object : ByteArrayInputStream(payload) {
            override fun read(b: ByteArray, off: Int, len: Int): Int {
                check(pos == 0) { "Cancelled import must not read another chunk" }
                return super.read(b, off, 1)
            }
        }
        val store = store()
        val error = assertThrows(ModelImportException::class.java) {
            store.importModel({ source }, token) { if (it > 0) assertTrue(token.cancel()) }
        }
        assertEquals(ModelImportError.CANCELLED, error.reason)
        assertFalse(Files.exists(partial))
        assertEquals(ModelPresence.MISSING, store.recover())
    }

    @Test
    fun cancellationAfterCommitBoundaryIsNotAccepted() {
        val token = ImportCancellation()
        var moved = false
        val store = ModelStore(root, profile, availableBytes = { Long.MAX_VALUE }, atomicMove = { from, to ->
            assertFalse(token.cancel())
            Files.move(from, to)
            moved = true
        })
        store.importModel({ payload.inputStream() }, token)
        assertTrue(moved)
        assertOldModelIntact(store)
    }

    @Test
    fun spacePreflightHappensBeforeSourceOpenAndPreservesOldModel() {
        store().importModel({ payload.inputStream() }, ImportCancellation())
        val store = ModelStore(root, profile, availableBytes = { profile.sizeBytes - 1 })
        val error = assertThrows(ModelImportException::class.java) {
            store.importModel({ error("Do not open with insufficient space") }, ImportCancellation())
        }
        assertEquals(ModelImportError.NO_SPACE, error.reason)
        assertOldModelIntact(store)
    }

    @Test
    fun detectsSpaceLostAfterPreflightBeforeActivation() {
        var space = Long.MAX_VALUE
        store().importModel({ payload.inputStream() }, ImportCancellation())
        val store = ModelStore(root, profile, availableBytes = { space })
        val error = assertThrows(ModelImportException::class.java) {
            store.importModel({ payload.inputStream() }, ImportCancellation()) { space = 0 }
        }
        assertEquals(ModelImportError.NO_SPACE, error.reason)
        assertOldModelIntact(store)
    }

    @Test
    fun revokedGrantOnOpenOrReadAndInterruptedReadKeepOldFile() {
        val store = store()
        store.importModel({ payload.inputStream() }, ImportCancellation())
        val failures = listOf(
            Pair<() -> InputStream, ModelImportError>({ throw SecurityException() }, ModelImportError.ACCESS_DENIED),
            Pair({ failingRead(SecurityException()) }, ModelImportError.ACCESS_DENIED),
            Pair({ failingRead(IOException()) }, ModelImportError.SOURCE_IO),
        )
        for ((open, reason) in failures) {
            val error = assertThrows(ModelImportException::class.java) { store.importModel(open, ImportCancellation()) }
            assertEquals(reason, error.reason)
            assertOldModelIntact(store)
        }
    }

    @Test
    fun failedAtomicMoveDoesNotFallBackToNonAtomicReplacement() {
        store().importModel({ payload.inputStream() }, ImportCancellation())
        val store = ModelStore(root, profile, availableBytes = { Long.MAX_VALUE }, atomicMove = { from, to ->
            assertEquals(from.parent, to.parent)
            assertArrayEquals(payload, Files.readAllBytes(to))
            throw AtomicMoveNotSupportedException(null, null, "synthetic failure")
        })
        val error = assertThrows(ModelImportException::class.java) {
            store.importModel({ payload.inputStream() }, ImportCancellation())
        }
        assertEquals(ModelImportError.STORAGE_IO, error.reason)
        assertOldModelIntact(store)
    }

    @Test
    fun recoveryRemovesOrphanAndDoesNotPromoteStagedData() {
        Files.write(partial, payload)
        assertEquals(ModelPresence.MISSING, store().recover())
        assertFalse(Files.exists(partial))
        store().importModel({ payload.inputStream() }, ImportCancellation())
        Files.write(partial, byteArrayOf(1))
        val restarted = store()
        assertEquals(ModelPresence.VERIFIED, restarted.recover())
        assertOldModelIntact(restarted)
        Files.write(active, payload.copyOf().apply { this[lastIndex] = 0 })
        assertEquals(ModelPresence.INVALID, restarted.recover())
        Files.write(active, byteArrayOf(0))
        assertEquals(ModelPresence.INVALID, restarted.recover())
        restarted.remove()
        assertEquals(ModelPresence.MISSING, restarted.recover())
    }

    private fun assertOldModelIntact(store: ModelStore) {
        assertArrayEquals(payload, Files.readAllBytes(active))
        assertFalse(Files.exists(partial))
        assertEquals(ModelPresence.VERIFIED, store.recover())
    }

    private fun failingRead(error: Exception): InputStream = object : InputStream() {
        private var first = true
        override fun read(): Int = if (first) { first = false; 0 } else throw error
        override fun read(b: ByteArray, off: Int, len: Int): Int { b[off] = read().toByte(); return 1 }
    }
}
