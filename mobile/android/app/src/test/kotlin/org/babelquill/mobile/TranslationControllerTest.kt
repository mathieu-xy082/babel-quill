package org.babelquill.mobile

import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.LifecycleOwner
import androidx.lifecycle.LifecycleRegistry
import kotlin.coroutines.CoroutineContext
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.collect
import kotlinx.coroutines.launch
import org.babelquill.mobile.core.*
import org.junit.Assert.*
import org.junit.Test

class TranslationControllerTest {
    @Test fun stoppingAndRecreatingUiDoesNotRestartGenerationOrLoseLastChunk() = exercise {
        var observed: TranslationState? = null
        fun screen() = Screen(scope, controller) { observed = it }
        val first = screen()
        first.event(Lifecycle.Event.ON_START)
        val id = start()
        assertEquals(TranslationPhase.STARTING, controller.state.value.phase)
        assertNull(controller.reserve("concurrent"))
        assertTrue(controller.begin(id) { finished++ })
        drain()
        assertEquals(TranslationPhase.LOADING, observed?.phase)
        driver.loaded.complete(Unit)
        drain()
        assertEquals(TranslationPhase.PREPARING, observed?.phase)
        driver.prepared.complete(Unit)
        drain()
        assertEquals(TranslationPhase.GENERATING, observed?.phase)
        assertEquals(0, observed?.tokens)
        first.event(Lifecycle.Event.ON_STOP)
        first.event(Lifecycle.Event.ON_DESTROY)
        driver.progress(GenerationProgress(1, 120L, null)) // token with no complete UTF-8 scalar
        driver.piece("Bon")
        driver.progress(GenerationProgress(2, 120L, 3.0))
        drain()
        val second = screen()
        second.event(Lifecycle.Event.ON_START)
        drain()
        assertEquals(id, observed?.id)
        assertEquals("Bon", observed?.output)
        assertEquals(2, observed?.tokens)
        assertEquals(120L, observed?.ttftNanos)
        assertEquals(3.0, observed?.tokensPerSecond)
        assertEquals(1, opened)
        driver.piece("jour !")
        driver.final.complete(GenerationEnd.COMPLETE)
        drain()
        assertEquals(TranslationPhase.CLEANING, observed?.phase)
        assertEquals("Bonjour !", observed?.output)
        assertEquals(0, released)
        driver.closed.complete(Unit)
        drain()
        assertEquals(TranslationPhase.COMPLETE, observed?.phase)
        assertEquals("Bonjour !", observed?.output)
        assertEquals(2, observed?.tokens)
        assertEquals(12, observed?.promptTokens)
        assertEquals(1, opened)
        assertEquals(1, released)
        assertEquals(1, finished)
        second.event(Lifecycle.Event.ON_STOP)
        second.event(Lifecycle.Event.ON_DESTROY)
    }

    @Test fun cancellationBeforeDispatchReleasesReservationWithoutOpeningModel() = exercise {
        val old = start()
        assertTrue(controller.begin(old) { finished++ })
        controller.cancel(old)
        controller.cancel(old)
        drain()
        assertEquals(TranslationPhase.CANCELLED, controller.state.value.phase)
        assertEquals(0, opened)
        assertEquals(1, released)
        assertEquals(1, finished)
        val next = start()
        controller.cancel(old)
        assertEquals(TranslationPhase.STARTING, controller.state.value.phase)
        assertTrue(controller.begin(next) { finished++ })
        drain()
        assertEquals(TranslationPhase.LOADING, controller.state.value.phase)
        driver.closed.complete(Unit)
        controller.cancel(next)
        drain()
        assertEquals(2, released)
    }

    @Test fun timeoutCancelsActiveWorkRetainsPartialAndOnlyReleasesAfterClose() = exercise {
        val id = runToGeneration()
        driver.piece("partiel")
        driver.progress(GenerationProgress(5, 90, 2.0))
        controller.cancel(id, timedOut = true)
        drain()
        assertEquals(TranslationPhase.CANCELLING, controller.state.value.phase)
        assertEquals(0, released)
        driver.piece("STALE")
        driver.closed.complete(Unit)
        drain()
        assertEquals(TranslationPhase.TIMEOUT, controller.state.value.phase)
        assertEquals("partiel", controller.state.value.output)
        assertEquals(5, controller.state.value.tokens)
        assertEquals(1, released)
        assertEquals(1, driver.closes)
        assertEquals(1, finished)
        assertNotNull(controller.reserve("retry"))
        driver.piece("STALE")
        assertEquals("", controller.state.value.output)
    }

    @Test fun reportsBudgetAndRejectsAnEmptyCompletedResult() {
        exercise {
            runToGeneration()
            driver.progress(GenerationProgress(256, 200, 8.0))
            driver.final.complete(GenerationEnd.OUTPUT_LIMIT)
            driver.closed.complete(Unit)
            drain()
            assertEquals(TranslationPhase.LIMIT, controller.state.value.phase)
            assertEquals(256, controller.state.value.tokens)
        }
        exercise {
            runToGeneration()
            driver.piece(" \n")
            driver.final.complete(GenerationEnd.COMPLETE)
            driver.closed.complete(Unit)
            drain()
            assertEquals(TranslationPhase.ERROR, controller.state.value.phase)
            assertEquals(EngineFailure.INFERENCE, controller.state.value.error)
        }
    }

    @Test fun rejectedForegroundStartReleasesReservationWithoutOpeningModel() = exercise {
        val id = start()
        controller.startFailed(id)
        assertEquals(TranslationPhase.START_FAILED, controller.state.value.phase)
        assertFalse(controller.begin(id) { finished++ })
        drain()
        assertEquals(0, opened)
        assertEquals(0, finished)
        assertEquals(1, released)
        assertNotNull(controller.reserve("retry"))
    }

    @Test fun deniedOrRevokedNotificationsDoNotInterruptTheJobAndExplicitCancelStillWorks() = exercise {
        val id = runToGeneration()
        var updates = 0
        postProgressNotification({ false }) { updates++ }
        postProgressNotification({ true }) { throw SecurityException("permission revoked") }
        assertEquals(0, updates)
        assertEquals(TranslationPhase.GENERATING, controller.state.value.phase)
        postProgressNotification({ true }) { updates++ }
        assertEquals(1, updates)
        controller.cancel(id) // Same identified command as the notification's cancel action.
        controller.cancel(id)
        driver.closed.complete(Unit)
        drain()
        assertEquals(TranslationPhase.CANCELLED, controller.state.value.phase)
        assertEquals(1, released)
        assertEquals(1, finished)
    }

    private fun exercise(block: Fixture.() -> Unit) {
        val fixture = Fixture()
        try { fixture.block() } finally {
            fixture.driver.closed.complete(Unit)
            fixture.scope.cancel()
            fixture.drain()
        }
    }

    private class Fixture {
        val dispatcher = QueueDispatcher()
        val scope = CoroutineScope(SupervisorJob() + dispatcher)
        val driver = Driver()
        var opened = 0
        var released = 0
        var finished = 0
        val controller = TranslationController(scope) {
            TranslationResources(AutoCloseable { released++ }) { opened++; driver }
        }
        fun start() = checkNotNull(controller.reserve("Source"))
        fun drain() = dispatcher.drain()
        fun runToGeneration(): Long {
            val id = start()
            driver.loaded.complete(Unit)
            driver.prepared.complete(Unit)
            assertTrue(controller.begin(id) { finished++ })
            drain()
            return id
        }
    }

    private class Driver : TranslationEngine {
        val info = LoadedEngine("CPU", "test", "fixture.gguf", 77)
        val loaded = CompletableDeferred<Unit>()
        val prepared = CompletableDeferred<Unit>()
        val final = CompletableDeferred<GenerationEnd>()
        val closed = CompletableDeferred<Unit>()
        var closes = 0
        lateinit var piece: (String) -> Unit
        lateinit var progress: (GenerationProgress) -> Unit
        override suspend fun load(): LoadedEngine { loaded.await(); return info }
        override suspend fun translate(request: SegmentRequest, onPrepared: (Int) -> Unit,
            onProgress: (GenerationProgress) -> Unit, emit: (String) -> Unit): SegmentResult {
            prepared.await()
            onPrepared(12)
            piece = emit
            var tokens = 0
            progress = { tokens = it.tokens; onProgress(it) }
            val end = final.await()
            return SegmentResult(end, 12, tokens, 120, 3.0, info)
        }
        override suspend fun close() { closes++; closed.await() }
    }

    private class Screen(scope: CoroutineScope, controller: TranslationController, observe: (TranslationState) -> Unit) : LifecycleOwner {
        override val lifecycle = LifecycleRegistry.createUnsafe(this)
        private var subscription: kotlinx.coroutines.Job? = null
        init {
            lifecycle.handleLifecycleEvent(Lifecycle.Event.ON_CREATE)
            lifecycle.addObserver(LifecycleEventObserver { _, event ->
                when (event) {
                    Lifecycle.Event.ON_START -> subscription = scope.launch { controller.state.collect(observe) }
                    Lifecycle.Event.ON_STOP -> subscription?.cancel()
                    else -> Unit
                }
            })
        }
        fun event(event: Lifecycle.Event) = lifecycle.handleLifecycleEvent(event)
    }

    private class QueueDispatcher : CoroutineDispatcher() {
        private val queue = ArrayDeque<Runnable>()
        override fun dispatch(context: CoroutineContext, block: Runnable) { queue.addLast(block) }
        fun drain() { while (queue.isNotEmpty()) queue.removeFirst().run() }
    }
}
