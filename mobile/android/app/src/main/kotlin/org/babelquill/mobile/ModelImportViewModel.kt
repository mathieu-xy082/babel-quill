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
import org.babelquill.mobile.core.HY_MT3_MOBILE_MODEL
import org.babelquill.mobile.core.ImportCancellation
import org.babelquill.mobile.core.ModelImportError
import org.babelquill.mobile.core.ModelImportException
import org.babelquill.mobile.core.ModelPresence
import org.babelquill.mobile.core.ModelStore

internal sealed interface ModelActivity {
    data object Checking : ModelActivity
    data object Idle : ModelActivity
    data object Removing : ModelActivity
    data object Cancelling : ModelActivity
    data class Copying(val percent: Int) : ModelActivity
}

internal data class ModelUiState(
    val presence: ModelPresence? = null,
    val activity: ModelActivity = ModelActivity.Checking,
    val error: ModelImportError? = null,
    val pickerFailed: Boolean = false,
)

class ModelImportViewModel(application: Application) : AndroidViewModel(application) {
    private val main = Handler(Looper.getMainLooper())
    private val resolver = application.contentResolver
    private val store by lazy {
        ModelStore(
            application.noBackupFilesDir.resolve("models").toPath(),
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
    private var running: DocumentImport? = null
    private var cleared = false
    internal var state by mutableStateOf(ModelUiState())
        private set

    init {
        worker.execute {
            val result = runCatching { store.recover() }
            publish {
                state = ModelUiState(
                    presence = result.getOrNull(),
                    activity = ModelActivity.Idle,
                    error = if (result.isFailure) ModelImportError.STORAGE_IO else null,
                )
            }
        }
    }

    @MainThread
    fun pickerFailed() {
        if (state.activity == ModelActivity.Idle) state = state.copy(error = null, pickerFailed = true)
    }

    @MainThread
    fun importModel(uri: Uri) {
        if (state.activity != ModelActivity.Idle) return
        if (uri.scheme != ContentResolver.SCHEME_CONTENT) {
            state = state.copy(error = ModelImportError.ACCESS_DENIED, pickerFailed = false)
            return
        }
        val job = DocumentImport()
        running = job
        val previous = state.presence
        state = state.copy(activity = ModelActivity.Copying(0), error = null, pickerFailed = false)
        worker.execute {
            var lastPercent = 0
            val error = try {
                store.importModel({ job.open(resolver, uri) }, job.token) { bytes ->
                    val percent = (bytes * 100 / HY_MT3_MOBILE_MODEL.sizeBytes).toInt()
                    if (percent != lastPercent) {
                        lastPercent = percent
                        publish {
                            if (running === job && state.activity is ModelActivity.Copying) {
                                state = state.copy(activity = ModelActivity.Copying(percent))
                            }
                        }
                    }
                }
                null
            } catch (failure: ModelImportException) {
                failure.reason
            } catch (_: IOException) {
                ModelImportError.STORAGE_IO
            } catch (_: SecurityException) {
                ModelImportError.STORAGE_IO
            }
            publish {
                running = null
                state = ModelUiState(
                    presence = if (error == null) ModelPresence.VERIFIED else previous,
                    activity = ModelActivity.Idle,
                    error = error,
                )
            }
        }
    }

    @MainThread
    fun cancelImport() {
        if (running?.cancel() == true) state = state.copy(activity = ModelActivity.Cancelling)
    }

    @MainThread
    fun removeModel() {
        if (state.activity != ModelActivity.Idle || state.presence == ModelPresence.MISSING) return
        val previous = state.presence
        state = state.copy(activity = ModelActivity.Removing, error = null, pickerFailed = false)
        worker.execute {
            val removed = runCatching { store.remove() }.isSuccess
            publish {
                state = ModelUiState(
                    presence = if (removed) ModelPresence.MISSING else previous,
                    activity = ModelActivity.Idle,
                    error = if (removed) null else ModelImportError.STORAGE_IO,
                )
            }
        }
    }

    private fun publish(update: () -> Unit) {
        main.post { if (!cleared) update() }
    }

    override fun onCleared() {
        cleared = true
        running?.cancel()
    }

    private companion object {
        // A newly opened Activity must not recover staging before an old worker exits.
        val worker = Executors.newSingleThreadExecutor { Thread(it, "model-store") }
    }
}

/** A short-lived read grant only. Never persist the URI or use provider names, paths or sizes. */
private class DocumentImport {
    val token = ImportCancellation()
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

    fun cancel(): Boolean {
        if (!token.cancel()) return false
        cancelled.set(true)
        // Both provider calls can block; neither belongs on the main thread.
        Thread({
            runCatching { stream.getAndSet(null)?.close() }
            runCatching { signal.cancel() }
        }, "model-import-cancel").start()
        return true
    }
}
