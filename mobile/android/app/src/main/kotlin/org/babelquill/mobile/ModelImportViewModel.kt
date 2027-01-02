package org.babelquill.mobile

import android.app.Application
import android.content.ContentResolver
import android.net.Uri
import android.os.CancellationSignal
import android.os.Handler
import android.os.Looper
import android.os.OperationCanceledException
import android.os.StatFs
import android.system.ErrnoException
import android.system.Os
import androidx.annotation.MainThread
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import java.io.FilterInputStream
import java.io.IOException
import java.io.InputStream
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import org.babelquill.mobile.core.HY_MT3_MOBILE_MODEL
import org.babelquill.mobile.core.ModelImportError
import org.babelquill.mobile.core.ModelImportException
import org.babelquill.mobile.core.ModelSlot
import org.babelquill.mobile.core.ModelStore
import org.babelquill.mobile.core.SegmentEngine
import org.babelquill.mobile.engine.LlamaDriver

class ModelImportViewModel(application: Application) : AndroidViewModel(application) {
    private val slot = sharedSlot(application)
    private val owner = Any()
    private val resolver = application.contentResolver
    val state = slot.state
    internal var pickerUnavailable by mutableStateOf(false)
        private set

    @MainThread
    fun pickerFailed() { pickerUnavailable = true }

    @MainThread
    fun pickerOpened() { pickerUnavailable = false }

    @MainThread
    fun importModel(uri: Uri) {
        val source = DocumentImport()
        slot.importModel(owner, {
            if (uri.scheme != ContentResolver.SCHEME_CONTENT) {
                throw ModelImportException(ModelImportError.ACCESS_DENIED)
            }
            source.open(resolver, uri)
        }, source::abortRead)
    }

    @MainThread
    fun cancelImport() = slot.cancelImport()

    @MainThread
    fun verifyModel() {
        pickerUnavailable = false
        slot.verifyModel()
    }

    @MainThread
    fun removeModel() {
        pickerUnavailable = false
        slot.removeModel()
    }

    // The ViewModel survives configuration changes, so the owner survives rotation too.
    @MainThread
    fun stopOwnedImport() = slot.cancelImport(owner)

    override fun onCleared() = stopOwnedImport()

    internal companion object {
        // All Activities in this process observe the same slot; never store the Activity or its URI here.
        private var slot: ModelSlot? = null
        private var translationController: TranslationController? = null

        @MainThread
        fun translations(application: Application): TranslationController = translationController ?: run {
            TranslationController(CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)) {
                val lease = sharedSlot(application).acquireVerifiedModel()
                lease?.let {
                    try {
                        val path = privateModelDirectory(application).resolve("${HY_MT3_MOBILE_MODEL.sha256}.gguf")
                        TranslationResources(it) { SegmentEngine(LlamaDriver(path)) }
                    } catch (failure: Throwable) {
                        it.close()
                        throw failure
                    }
                }
            }.also { translationController = it }
        }

        @MainThread
        private fun sharedSlot(application: Application): ModelSlot = slot ?: run {
            val main = Handler(Looper.getMainLooper())
            ModelSlot(
                storageFactory = { privateStore(application) },
                spec = HY_MT3_MOBILE_MODEL,
                worker = Executors.newSingleThreadExecutor { Thread(it, "model-store") },
                ui = { main.post(it) },
            ).also { slot = it }
        }

        private fun privateModelDirectory(application: Application) = application.noBackupFilesDir.resolve("models").toPath()

        private fun privateStore(application: Application) = ModelStore(
            privateModelDirectory(application),
            HY_MT3_MOBILE_MODEL,
            availableBytes = { path ->
                try {
                    StatFs(path.toString()).availableBytes
                } catch (failure: IllegalArgumentException) {
                    throw IOException("Could not inspect private storage", failure)
                }
            },
            atomicMove = { staged, active ->
                try {
                    Os.rename(staged.toString(), active.toString())
                } catch (failure: ErrnoException) {
                    throw IOException("Could not activate the private model", failure)
                }
            },
        )
    }
}

/** A short-lived read grant only. Never persist the URI or use provider names, paths or sizes. */
private class DocumentImport {
    private val signal = CancellationSignal()
    private val cancelled = AtomicBoolean()
    private val stream = AtomicReference<InputStream?>()

    fun open(resolver: ContentResolver, uri: Uri): InputStream {
        val input = try {
            val descriptor = resolver.openAssetFileDescriptor(uri, "r", signal)
                ?: throw IOException("Provider returned no descriptor")
            try {
                descriptor.createInputStream()
            } catch (error: Exception) {
                runCatching { descriptor.close() }
                throw error
            }
        } catch (error: OperationCanceledException) {
            throw IOException("Provider cancelled the source open", error)
        } catch (error: RuntimeException) {
            if (error is SecurityException) throw error
            throw IOException("Provider could not open the document", error)
        }
        stream.set(input)
        if (cancelled.get()) {
            if (stream.compareAndSet(input, null)) runCatching { input.close() }
            throw IOException("Import cancelled")
        }
        return object : FilterInputStream(input) {
            override fun close() {
                if (stream.compareAndSet(input, null)) input.close()
            }
        }
    }

    fun abortRead() {
        cancelled.set(true)
        // Both provider calls can block; neither belongs on the main thread.
        Thread({
            runCatching { stream.getAndSet(null)?.close() }
            runCatching { signal.cancel() }
        }, "model-import-cancel").start()
    }
}
