package org.babelquill.mobile.engine

import java.io.IOException
import java.nio.ByteBuffer
import java.nio.CharBuffer
import java.nio.charset.CodingErrorAction
import java.nio.file.Path
import kotlinx.coroutines.CancellationException
import org.babelquill.mobile.core.*

/** The application must hold a lease on its verified private slot for the session's lifetime. */
class LlamaDriver(private val verifiedCopy: Path) : SegmentDriver {
    override fun open(cancel: StopSignal): SegmentSession {
        val threads = Runtime.getRuntime().availableProcessors().coerceIn(1, 4)
        val revision = NativeBridge.revision()
        val id = NativeBridge.open(verifiedCopy.toString().encodeToByteArray(), cancel, threads)
        if (id == 0L && cancel.stopped) throw CancellationException("Load cancelled")
        if (id == 0L) throw IOException("No native session")
        return LlamaSession(id, revision)
    }
}

private class LlamaSession(private val id: Long, revision: String) : SegmentSession {
    private var closed = false
    override val backend = "CPU"
    override val version = "llama.cpp $revision"
    override val model = HY_MT3_MOBILE_MODEL.fileName

    override fun tokenize(prompt: EnginePrompt): Int {
        check(!closed && prompt.role == "user")
        return NativeBridge.count(id, prompt.content.encodeToByteArray())
    }

    override fun generate(prompt: EnginePrompt, maxTokens: Int, cancel: StopSignal,
        onProgress: (GenerationProgress) -> Unit, emit: (String) -> Unit): DriverResult {
        check(!closed && prompt.role == "user")
        val s = prompt.sampling
        val pieces = NativePieces(onProgress, emit)
        val result = NativeBridge.generate(id, prompt.content.encodeToByteArray(), maxTokens,
            s.temperature, s.topP, s.topK, s.repeatPenalty, s.seed, cancel, pieces)
        if (result.size != 4) throw IOException("Invalid native result")
        val end = when (result[0]) {
            0L -> GenerationEnd.COMPLETE
            1L -> GenerationEnd.OUTPUT_LIMIT
            2L -> GenerationEnd.CANCELLED
            else -> throw IOException("Unknown native result")
        }
        if (end != GenerationEnd.CANCELLED && !cancel.stopped) pieces.finish()
        val count = result[1].toInt()
        val rate = result[3].takeIf { it > 0 && count > 1 }?.let { (count - 1) * 1e9 / it }
        return DriverResult(end, count, result[2].takeIf { it >= 0 }, rate)
    }

    override fun close() {
        if (!closed) {
            closed = true
            NativeBridge.close(id)
        }
    }
}

internal object NativeBridge {
    init { System.loadLibrary("babel_quill_llama") }
    external fun revision(): String
    external fun open(path: ByteArray, stop: StopSignal, threads: Int): Long
    external fun count(id: Long, prompt: ByteArray): Int
    external fun generate(id: Long, prompt: ByteArray, maxTokens: Int, temperature: Float,
        topP: Float, topK: Int, repeatPenalty: Float, seed: Int, stop: StopSignal, callback: NativePieces): LongArray
    external fun close(id: Long)
}

/** Pieces can split a UTF-8 scalar across tokens. Decode complete text incrementally. */
internal class NativePieces(
    private val onProgress: (GenerationProgress) -> Unit = {},
    private val emitText: (String) -> Unit,
) {
    private val decoder = Charsets.UTF_8.newDecoder()
        .onMalformedInput(CodingErrorAction.REPLACE).onUnmappableCharacter(CodingErrorAction.REPLACE)
    private var pending = ByteArray(0)

    fun emit(piece: ByteArray, tokens: Int, ttft: Long, elapsed: Long) {
        val rate = elapsed.takeIf { tokens > 1 && it > 0 }?.let { (tokens - 1) * 1e9 / it }
        onProgress(GenerationProgress(tokens, ttft.takeIf { it >= 0 }, rate))
        decode(piece, false)
    }
    fun finish() = decode(ByteArray(0), true)

    private fun decode(piece: ByteArray, end: Boolean) {
        val bytes = ByteBuffer.wrap(pending + piece)
        val output = CharBuffer.allocate(bytes.remaining() + 1)
        check(decoder.decode(bytes, output, end).isUnderflow)
        if (end) check(decoder.flush(output).isUnderflow)
        pending = ByteArray(bytes.remaining()).also { bytes.get(it) }
        output.flip()
        if (output.hasRemaining()) emitText(output.toString())
    }
}
