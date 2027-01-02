package org.babelquill.mobile.core

import java.io.IOException
import java.io.InputStream
import java.util.concurrent.Executor
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow

interface ModelStorage {
    fun recover(): ModelPresence
    fun importModel(open: () -> InputStream, cancellation: ImportCancellation, progress: (Long) -> Unit = {})
    fun remove()
}

sealed interface ModelOperation {
    data object Checking : ModelOperation
    data object Idle : ModelOperation
    data object Removing : ModelOperation
    data object Cancelling : ModelOperation
    data class Copying(val percent: Int) : ModelOperation
}

data class ModelSlotState(
    val presence: ModelPresence? = null,
    val operation: ModelOperation = ModelOperation.Checking,
    val error: ModelImportError? = null,
    val inUse: Boolean = false,
) {
    val canImport get() = operation == ModelOperation.Idle && !inUse
    val canVerify get() = canImport && presence == null
    val canRemove get() = canImport && presence != ModelPresence.MISSING
}

/**
 * One instance owns the private slot for the process. Call actions on the UI thread;
 * [ui] dispatches storage results back to that same thread in order. Only [worker] touches storage.
 */
class ModelSlot(
    storageFactory: () -> ModelStorage,
    private val spec: ModelSpec,
    private val worker: Executor,
    private val ui: Executor,
) {
    private val storage by lazy(storageFactory)
    private val current = MutableStateFlow(ModelSlotState())
    val state = current.asStateFlow()
    private var running: Import? = null

    init {
        checkModel()
    }

    /** Hold on the UI thread until the native session is closed; MMAP must not race mutations. */
    fun acquireVerifiedModel(): AutoCloseable? {
        val snapshot = state.value
        if (snapshot.presence != ModelPresence.VERIFIED || !snapshot.canImport) return null
        current.value = snapshot.copy(inUse = true)
        var released = false
        return AutoCloseable {
            if (!released) {
                released = true
                current.value = state.value.copy(inUse = false)
            }
        }
    }

    fun verifyModel() {
        if (state.value.canVerify) checkModel()
    }

    private fun checkModel() {
        current.value = ModelSlotState()
        worker.execute {
            val result = storageCall { storage.recover() }
            ui.execute {
                current.value = ModelSlotState(result.getOrNull(), ModelOperation.Idle, result.error())
            }
        }
    }

    fun removeModel() {
        if (!state.value.canRemove) return
        // Invalidate the verified label for every observer before touching the file.
        current.value = ModelSlotState(operation = ModelOperation.Removing)
        worker.execute {
            val result = storageCall { storage.remove() }
            ui.execute {
                val presence = if (result.isSuccess) ModelPresence.MISSING else null
                current.value = ModelSlotState(presence, ModelOperation.Idle, result.error())
            }
        }
    }

    fun importModel(owner: Any, open: () -> InputStream, abortRead: () -> Unit = {}) {
        val previous = state.value
        if (!previous.canImport) return
        val job = Import(owner, abortRead)
        running = job
        current.value = previous.copy(operation = ModelOperation.Copying(0), error = null)
        worker.execute {
            var lastPercent = 0
            val result = storageCall {
                storage.importModel(open, job.token) { bytes ->
                    val percent = (bytes * 100 / spec.sizeBytes).toInt()
                    if (percent != lastPercent) {
                        lastPercent = percent
                        ui.execute {
                            val visible = state.value
                            if (running === job && visible.operation is ModelOperation.Copying) {
                                current.value = visible.copy(operation = ModelOperation.Copying(percent))
                            }
                        }
                    }
                }
            }
            ui.execute {
                running = null
                val presence = if (result.isSuccess) ModelPresence.VERIFIED else previous.presence
                current.value = ModelSlotState(presence, ModelOperation.Idle, result.error())
            }
        }
    }

    /** An explicit Cancel works from any visible client; lifecycle stops are owner-scoped. */
    fun cancelImport(owner: Any? = null) {
        val job = running ?: return
        if (owner != null && job.owner !== owner) return
        if (!job.token.cancel()) return
        current.value = state.value.copy(operation = ModelOperation.Cancelling)
        job.abortRead()
    }

    private class Import(val owner: Any, val abortRead: () -> Unit) {
        val token = ImportCancellation()
    }

    private fun <T> storageCall(operation: () -> T): Result<T> = try {
        Result.success(operation())
    } catch (error: IOException) {
        Result.failure(error)
    } catch (error: SecurityException) {
        Result.failure(error)
    }

    private fun Result<*>.error(): ModelImportError? = exceptionOrNull()?.let {
        (it as? ModelImportException)?.reason ?: ModelImportError.STORAGE_IO
    }
}
