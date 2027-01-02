package org.babelquill.mobile.core

import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.*

const val ENGINE_CONTEXT = 2048

data class SegmentRequest(val text: String, val source: String, val target: String, val maxTokens: Int)
data class EngineSampling(val temperature: Float, val topP: Float, val topK: Int, val repeatPenalty: Float, val seed: Int)
data class EnginePrompt(val role: String, val content: String, val sampling: EngineSampling)
data class LoadedEngine(val backend: String, val version: String, val model: String, val loadNanos: Long)
enum class GenerationEnd { COMPLETE, OUTPUT_LIMIT, CANCELLED }
enum class EngineFailure { BUSY, CLOSED, NOT_LOADED, LOAD, CONTEXT, INFERENCE, REQUEST }
class EngineException(val reason: EngineFailure, cause: Throwable? = null) : Exception(reason.name, cause)
data class GenerationProgress(val tokens: Int, val ttftNanos: Long?, val tokensPerSecond: Double?)
data class DriverResult(val end: GenerationEnd, val outputTokens: Int, val ttftNanos: Long?, val tokensPerSecond: Double?)
data class SegmentResult(
    val end: GenerationEnd, val promptTokens: Int, val outputTokens: Int,
    val ttftNanos: Long?, val tokensPerSecond: Double?, val engine: LoadedEngine,
)

class StopSignal internal constructor() {
    private val flag = AtomicBoolean()
    val stopped get() = flag.get()
    internal fun stop() { flag.set(true) }
}

fun interface SegmentDriver { fun open(cancel: StopSignal): SegmentSession }
interface SegmentSession : AutoCloseable {
    val backend: String
    val version: String
    val model: String
    fun tokenize(prompt: EnginePrompt): Int
    /** The chunk callback runs on the worker; it must not block or touch the UI directly. */
    fun generate(prompt: EnginePrompt, maxTokens: Int, cancel: StopSignal,
        onProgress: (GenerationProgress) -> Unit, emit: (String) -> Unit): DriverResult
}

/** A single asynchronous session. Concurrent commands fail fast; close cancels and waits off the UI. */
interface TranslationEngine {
    suspend fun load(): LoadedEngine
    suspend fun translate(request: SegmentRequest, onPrepared: (Int) -> Unit = {},
        onProgress: (GenerationProgress) -> Unit = {}, emit: (String) -> Unit): SegmentResult
    suspend fun close()
}

class SegmentEngine(private val driver: SegmentDriver, private val worker: CoroutineDispatcher = Dispatchers.IO) : TranslationEngine {
    private val serial = Mutex()
    private val gate = Any()
    private var closed = false
    private var active: StopSignal? = null
    // Only accessed under serial, with native work on worker.
    private var session: SegmentSession? = null
    private var info: LoadedEngine? = null

    override suspend fun load(): LoadedEngine = operation(EngineFailure.LOAD) { stop ->
        info ?: run {
            val start = System.nanoTime()
            val opened = driver.open(stop)
            try {
                if (stop.stopped) throw CancellationException("Load cancelled")
                LoadedEngine(opened.backend, opened.version, opened.model, System.nanoTime() - start).also {
                    session = opened
                    info = it
                }
            } catch (failure: Throwable) {
                opened.close()
                throw failure
            }
        }
    }

    suspend fun tokenize(request: SegmentRequest): Int = operation(EngineFailure.INFERENCE) { _ ->
        requireSession().tokenize(prompt(request))
    }

    override suspend fun translate(request: SegmentRequest, onPrepared: (Int) -> Unit,
        onProgress: (GenerationProgress) -> Unit, emit: (String) -> Unit): SegmentResult =
        operation(EngineFailure.INFERENCE) { stop ->
            val model = requireSession()
            val prompt = prompt(request)
            val count = model.tokenize(prompt)
            if (count < 1 || request.maxTokens > ENGINE_CONTEXT - count) throw EngineException(EngineFailure.CONTEXT)
            if (!stop.stopped) onPrepared(count)
            var hasText = false
            val result = if (stop.stopped) DriverResult(GenerationEnd.CANCELLED, 0, null, null)
                else model.generate(prompt, request.maxTokens, stop, { if (!stop.stopped) onProgress(it) }) { chunk ->
                    if (!stop.stopped) {
                        hasText = hasText || chunk.isNotBlank()
                        emit(chunk)
                    }
                }
            val end = if (stop.stopped) GenerationEnd.CANCELLED else result.end
            // End-of-generation alone doesn't imply a usable translation (e.g. immediate EOG).
            if (end == GenerationEnd.COMPLETE && !hasText) throw EngineException(EngineFailure.INFERENCE)
            SegmentResult(end, count, result.outputTokens,
                result.ttftNanos, result.tokensPerSecond, checkNotNull(info))
        }

    fun cancel() { synchronized(gate) { active?.stop() } }

    override suspend fun close() {
        synchronized(gate) { closed = true; active?.stop() }
        withContext(NonCancellable + worker) {
            serial.withLock {
                val owned = session
                session = null
                info = null
                owned?.close()
            }
        }
    }

    private fun requireSession() = session ?: throw EngineException(EngineFailure.NOT_LOADED)

    private suspend fun <T> operation(reason: EngineFailure, work: (StopSignal) -> T): T {
        val signal = synchronized(gate) {
            if (closed) throw EngineException(EngineFailure.CLOSED)
            if (!serial.tryLock()) throw EngineException(EngineFailure.BUSY)
            StopSignal().also { active = it }
        }
        try {
            // Cancel native work promptly, without releasing the mutex before the worker exits.
            return coroutineScope {
                suspendCancellableCoroutine { continuation ->
                    continuation.invokeOnCancellation { signal.stop() }
                    launch(worker) {
                        continuation.resumeWith(runCatching { work(signal) })
                    }
                }
            }
        } catch (error: CancellationException) {
            throw error
        } catch (error: EngineException) {
            throw error
        } catch (error: Exception) {
            throw EngineException(reason, error)
        } catch (error: LinkageError) {
            throw EngineException(reason, error)
        } finally {
            synchronized(gate) { active = null; serial.unlock() }
        }
    }

    private fun prompt(request: SegmentRequest): EnginePrompt {
        // Bound allocation and JNI input before tokenization. User text remains a single user message.
        if (request.text.isBlank() || request.text.length > 16_384 || request.maxTokens !in 1..ENGINE_CONTEXT) {
            throw EngineException(EngineFailure.REQUEST)
        }
        val payload = try {
            completionPayload(HY_MT3_MOBILE_MODEL.fileName, request.maxTokens, request.text, emptyMap(), request.source, request.target)
        } catch (error: IllegalArgumentException) {
            throw EngineException(EngineFailure.REQUEST, error)
        }
        val message = payload.getValue("messages").jsonArray.single().jsonObject
        fun field(name: String) = payload.getValue(name).jsonPrimitive
        return EnginePrompt(message.getValue("role").jsonPrimitive.content, message.getValue("content").jsonPrimitive.content,
            EngineSampling(field("temperature").float, field("top_p").float, field("top_k").int,
                field("repeat_penalty").float, field("seed").int))
    }
}
