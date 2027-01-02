package org.babelquill.mobile.core

import java.io.IOException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.async
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test

class SegmentEngineTest {
    private val request = SegmentRequest("Привет 👋", "ru", "fr", 3)

    @Test fun failedLoadCanBeRetriedAndCloseIsIdempotent() = exercise { engine, driver ->
        driver.failLoad = true
        assertEquals(EngineFailure.LOAD, runCatching { engine.load() }.exceptionOrNull().let { (it as EngineException).reason })
        driver.failLoad = false
        assertEquals("CPU", engine.load().backend)
        engine.close()
        engine.close()
        assertEquals(1, driver.closed)
        assertEquals(EngineFailure.CLOSED, runCatching { engine.tokenize(request) }.exceptionOrNull().let { (it as EngineException).reason })
    }

    @Test fun contextLimitNeverStartsGenerationAndOutputLimitIsNotSuccess() = exercise { engine, driver ->
        engine.load()
        driver.count = 2046
        assertEquals(EngineFailure.CONTEXT, runCatching { engine.translate(request) {} }.exceptionOrNull().let { (it as EngineException).reason })
        assertEquals(0, driver.generations)
        driver.count = 12
        val parts = mutableListOf<String>()
        val result = engine.translate(request) { parts += it }
        assertEquals(listOf("Bonjour"), parts)
        assertEquals(GenerationEnd.OUTPUT_LIMIT, result.end)
        assertEquals(12, result.promptTokens)
        assertEquals(1, result.outputTokens)
        assertEquals("user", driver.lastPrompt!!.role)
        assertTrue(driver.lastPrompt!!.content.endsWith(request.text))
        assertEquals(20, driver.lastPrompt!!.sampling.topK)
        driver.end = GenerationEnd.COMPLETE
        assertEquals(GenerationEnd.COMPLETE, engine.translate(request) {}.end)
    }

    @Test fun busyJobCanBeCancelledAndCloseWaitsForItsRelease() = exercise { engine, driver ->
        engine.load()
        driver.block = true
        val task = async { engine.translate(request) {} }
        // Yield to the request before waiting for its worker.
        kotlinx.coroutines.yield()
        assertTrue(driver.started.await(5, TimeUnit.SECONDS))
        try {
            assertEquals(EngineFailure.BUSY, runCatching { engine.tokenize(request) }.exceptionOrNull().let { (it as EngineException).reason })
            val closing = launch { engine.close() }
            kotlinx.coroutines.yield()
            assertEquals(0, driver.closed)
            driver.release.countDown()
            assertEquals(GenerationEnd.CANCELLED, task.await().end)
            closing.join()
            assertEquals(1, driver.closed)
        } finally { driver.release.countDown() }
    }

    @Test fun immediateEogAndWhitespaceAreNotSuccessfulTranslations() = exercise { engine, driver ->
        engine.load()
        driver.end = GenerationEnd.COMPLETE
        for (pieces in listOf(emptyList(), listOf(" \n", "\t\u00a0"))) {
            driver.pieces = pieces
            val failure = runCatching { engine.translate(request) {} }.exceptionOrNull() as EngineException
            assertEquals(EngineFailure.INFERENCE, failure.reason)
        }
        driver.pieces = listOf(" ", "Bon", "jour !")
        val streamed = mutableListOf<String>()
        assertEquals(GenerationEnd.COMPLETE, engine.translate(request) { streamed += it }.end)
        assertEquals(driver.pieces, streamed)
    }

    @Test fun cancellingRunningJobSignalsWorkerAndKeepsEngineBusyUntilWorkerExits() = exercise { engine, driver ->
        engine.load()
        driver.block = true
        val task = launch { engine.translate(request) {} }
        try {
            kotlinx.coroutines.yield()
            assertTrue(driver.started.await(5, TimeUnit.SECONDS))
            task.cancel()
            assertTrue(checkNotNull(driver.generationStop).stopped)
            assertFalse(task.isCompleted)
            val failure = runCatching { engine.tokenize(request) }.exceptionOrNull() as EngineException
            assertEquals(EngineFailure.BUSY, failure.reason)
        } finally { driver.release.countDown() }
        task.join()
        assertTrue(task.isCancelled)
        assertEquals(12, engine.tokenize(request))
        assertEquals(0, driver.closed)

        driver.block = false
        driver.end = GenerationEnd.COMPLETE
        val streamed = mutableListOf<String>()
        val retried = engine.translate(request) { streamed += it }
        assertEquals(GenerationEnd.COMPLETE, retried.end)
        assertEquals(listOf("Bonjour"), streamed)
        assertEquals(2, driver.generations)

        engine.close()
        engine.close()
        assertEquals(1, driver.closed)
    }

    private fun exercise(block: suspend kotlinx.coroutines.CoroutineScope.(SegmentEngine, FakeDriver) -> Unit) {
        Executors.newSingleThreadExecutor().asCoroutineDispatcher().use { worker ->
            runBlocking {
                val driver = FakeDriver()
                val engine = SegmentEngine(driver, worker)
                try { block(engine, driver) } finally { engine.close() }
            }
        }
    }

    private class FakeDriver : SegmentDriver, SegmentSession {
        var failLoad = false
        var count = 12
        var closed = 0
        var generations = 0
        var lastPrompt: EnginePrompt? = null
        var end = GenerationEnd.OUTPUT_LIMIT
        var pieces = listOf("Bonjour")
        var block = false
        var generationStop: StopSignal? = null
        val started = CountDownLatch(1)
        val release = CountDownLatch(1)
        override fun open(cancel: StopSignal): SegmentSession {
            if (failLoad) throw IOException("fixture")
            return this
        }
        override val backend = "CPU"
        override val version = "fixture"
        override val model = "fixture.gguf"
        override fun tokenize(prompt: EnginePrompt): Int { lastPrompt = prompt; return count }
        override fun generate(prompt: EnginePrompt, maxTokens: Int, cancel: StopSignal,
            onProgress: (GenerationProgress) -> Unit, emit: (String) -> Unit): DriverResult {
            generations++
            generationStop = cancel
            if (block) { started.countDown(); check(release.await(5, TimeUnit.SECONDS)) }
            if (cancel.stopped) return DriverResult(GenerationEnd.CANCELLED, 0, null, null)
            pieces.forEach(emit)
            return DriverResult(end, pieces.size, 1000L.takeIf { pieces.isNotEmpty() }, null)
        }
        override fun close() { closed++ }
    }
}
