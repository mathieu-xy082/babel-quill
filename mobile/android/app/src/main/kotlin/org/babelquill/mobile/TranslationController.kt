package org.babelquill.mobile

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.babelquill.mobile.core.*

internal const val OUTPUT_BUDGET = 256
internal const val MAX_SOURCE_LENGTH = 16_384

internal enum class TranslationPhase(val busy: Boolean = false) {
    IDLE, STARTING(true), LOADING(true), PREPARING(true), GENERATING(true),
    CLEANING(true), CANCELLING(true), COMPLETE, LIMIT, CANCELLED, ERROR, START_FAILED, TIMEOUT, INTERRUPTED,
}

internal data class TranslationState(
    val id: Long = 0,
    val source: String = "",
    val phase: TranslationPhase = TranslationPhase.IDLE,
    val output: String = "",
    val loaded: LoadedEngine? = null,
    val promptTokens: Int? = null,
    val tokens: Int = 0,
    val ttftNanos: Long? = null,
    val tokensPerSecond: Double? = null,
    val error: EngineFailure? = null,
)

internal data class TranslationResources(val lease: AutoCloseable, val createEngine: () -> TranslationEngine)

// UI recovery if a successful start request is never delivered; this does not extend Android's deadline.
private const val START_ACK_TIMEOUT_MILLIS = 10_000L

/** A denied or revoked notification permission affects updates, not foreground admission. */
internal fun postProgressNotification(isAllowed: () -> Boolean, post: () -> Unit) {
    try { if (isAllowed()) post() } catch (_: SecurityException) { /* revoked after the check */ }
}

/** Process-memory state. The started service admits work; screens only observe and send commands. */
internal class TranslationController(
    private val scope: CoroutineScope,
    private val awaitStartDeadline: suspend () -> Unit = { delay(START_ACK_TIMEOUT_MILLIS) },
    private val acquire: () -> TranslationResources?,
) {
    private val current = MutableStateFlow(TranslationState())
    val state = current.asStateFlow()
    private var nextId = 0L
    private var job: Job? = null
    private var stopReason: TranslationPhase? = null
    private var reservation: TranslationResources? = null
    private var startDeadline: Job? = null

    // Commands execute on the process main thread. Worker events are synchronous and use atomic
    // updates, so the final UI publication cannot overtake the last UTF-8 fragment.
    fun reserve(source: String): Long? {
        if (state.value.phase.busy || source.isBlank() || source.length > MAX_SOURCE_LENGTH) return null
        // ModelSlot admits reads and mutations on the same main thread: a late SAF callback
        // cannot change the verified copy once this request has been accepted.
        reservation = acquire() ?: return null
        stopReason = null
        val id = ++nextId
        current.value = TranslationState(id, source, TranslationPhase.STARTING)
        return id
    }

    fun request(source: String, dispatch: (Long) -> Boolean): Long? {
        val id = reserve(source) ?: return null
        val accepted = try { dispatch(id) } catch (_: IllegalStateException) {
            false
        } catch (_: SecurityException) {
            false
        }
        if (!accepted) startFailed(id)
        else if (isWaitingForStart(id)) {
            val deadline = scope.launch(start = CoroutineStart.LAZY) {
                awaitStartDeadline()
                startFailed(id)
            }
            startDeadline = deadline
            deadline.start()
        }
        return id
    }

    fun isWaitingForStart(id: Long): Boolean =
        state.value.let { it.id == id && it.phase == TranslationPhase.STARTING } && job == null

    fun startFailed(id: Long) {
        if (!isWaitingForStart(id)) return
        clearStartDeadline()
        releaseReservation()
        current.update { it.copy(phase = TranslationPhase.START_FAILED) }
    }

    // Called only after Android has accepted the foreground notification.
    fun begin(id: Long, finished: () -> Unit): Boolean {
        if (!isWaitingForStart(id)) return false
        val pending = state.value
        val reserved = checkNotNull(reservation)
        clearStartDeadline()
        var terminal = TranslationPhase.ERROR
        var error: EngineFailure? = null
        val next = scope.launch(start = CoroutineStart.LAZY) {
            try {
                val engine = reserved.createEngine()
                try {
                    val loaded = engine.load()
                    current.update { it.copy(loaded = loaded, phase = TranslationPhase.PREPARING) }
                    val result = engine.translate(
                        SegmentRequest(pending.source, "ru", "fr", OUTPUT_BUDGET),
                        onPrepared = { count -> workerEvent(id, TranslationPhase.PREPARING) {
                            it.copy(phase = TranslationPhase.GENERATING, promptTokens = count)
                        } },
                        onProgress = { progress -> workerEvent(id, TranslationPhase.GENERATING) {
                            it.copy(tokens = progress.tokens, ttftNanos = progress.ttftNanos,
                                tokensPerSecond = progress.tokensPerSecond)
                        } },
                        emit = { text -> workerEvent(id, TranslationPhase.GENERATING) { it.copy(output = it.output + text) } },
                    )
                    terminal = when (result.end) {
                        GenerationEnd.COMPLETE -> if (state.value.output.isNotBlank()) TranslationPhase.COMPLETE else {
                            error = EngineFailure.INFERENCE
                            TranslationPhase.ERROR
                        }
                        GenerationEnd.OUTPUT_LIMIT -> TranslationPhase.LIMIT
                        GenerationEnd.CANCELLED -> TranslationPhase.CANCELLED
                    }
                    current.update { it.copy(promptTokens = result.promptTokens, tokens = result.outputTokens,
                        ttftNanos = result.ttftNanos, tokensPerSecond = result.tokensPerSecond) }
                } finally {
                    current.update {
                        if (it.phase != TranslationPhase.CANCELLING) it.copy(phase = TranslationPhase.CLEANING) else it
                    }
                    withContext(NonCancellable) { engine.close() }
                }
            } catch (failure: CancellationException) {
                throw failure
            } catch (failure: EngineException) {
                terminal = TranslationPhase.ERROR
                error = failure.reason
            } catch (_: Exception) {
                terminal = TranslationPhase.ERROR
                error = EngineFailure.INFERENCE
            } catch (_: LinkageError) {
                terminal = TranslationPhase.ERROR
                error = EngineFailure.INFERENCE
            }
        }
        job = next
        next.invokeOnCompletion { cause ->
            scope.launch {
                if (job === next) {
                    val end = stopReason ?: if (cause is CancellationException) TranslationPhase.CANCELLED else terminal
                    job = null
                    // Completion runs even if the body was never dispatched, and only after native close.
                    releaseReservation()
                    try { finished() } finally { current.update { it.copy(phase = end, error = error) } }
                }
            }
        }
        current.update { it.copy(phase = TranslationPhase.LOADING) }
        next.start()
        return true
    }

    fun cancel(id: Long, timedOut: Boolean = false, interrupted: Boolean = false) {
        val snapshot = state.value
        if (snapshot.id != id || !snapshot.phase.busy || snapshot.phase == TranslationPhase.CANCELLING) return
        if (snapshot.phase == TranslationPhase.CLEANING && !timedOut && !interrupted) return
        val end = when {
            timedOut -> TranslationPhase.TIMEOUT
            interrupted -> TranslationPhase.INTERRUPTED
            else -> TranslationPhase.CANCELLED
        }
        stopReason = end
        val active = job
        if (active == null) {
            clearStartDeadline()
            releaseReservation()
            current.update { it.copy(phase = end) }
        } else {
            current.update { it.copy(phase = TranslationPhase.CANCELLING) }
            active.cancel()
        }
    }

    private fun clearStartDeadline() {
        startDeadline?.cancel()
        startDeadline = null
    }

    private fun releaseReservation() {
        val owned = reservation
        reservation = null
        owned?.lease?.close()
    }

    private inline fun workerEvent(id: Long, phase: TranslationPhase, transform: (TranslationState) -> TranslationState) {
        current.update { if (it.id == id && it.phase == phase) transform(it) else it }
    }
}
