package org.babelquill.mobile

import java.io.InputStream
import java.util.concurrent.Executor
import kotlin.coroutines.CoroutineContext
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import org.babelquill.mobile.core.*
import org.junit.Assert.*
import org.junit.Test

class ForegroundTranslationCommandsTest {
    @Test fun cancelledUndeliveredStartCannotStopImmediateRetry() = exercise {
        val old = request(10)
        controller.cancel(old)
        assertEquals(TranslationPhase.CANCELLED, phase)
        assertFalse(slot.state.value.inUse)
        assertEquals(1, leasesReleased)
        val retry = request(11)
        commands.start(old, 10)
        assertEquals(listOf<Long?>(null), promotions)
        assertEquals(listOf(10), stopAttempts)
        assertEquals(0, demotions) // Android already knows about 11.
        assertEquals(TranslationPhase.STARTING, phase)
        assertEquals(0, engineOpens)
        commands.start(retry, 11)
        drain()
        assertEquals(TranslationPhase.GENERATING, phase)
        assertEquals(listOf(null, retry), promotions)
        assertEquals(1, engineOpens)
        // Notification commands have their own startId, even when out of date.
        lastRequested = 12
        commands.cancel(old, 12)
        assertEquals(TranslationPhase.GENERATING, phase)
        lastRequested = 13
        commands.start(old, 13)
        assertEquals(listOf(null, retry), promotions)
        assertEquals(1, engineOpens)
        commands.timeout(10)
        assertEquals(TranslationPhase.GENERATING, phase)
        finish()
        assertEquals(listOf(10, 13), stopAttempts)
        assertEquals(TranslationPhase.COMPLETE, phase)
        assertEquals(1, demotions)
        assertEquals(2, leasesReleased)
    }

    @Test fun cancelledUndeliveredStartAloneAcknowledgesAndroidButNeverOpensEngine() = exercise {
        val old = request(10)
        controller.cancel(old)
        commands.start(old, 10)
        drain()
        assertEquals(listOf<Long?>(null), promotions)
        assertEquals(listOf(10), stopAttempts)
        assertEquals(1, demotions)
        assertEquals(TranslationPhase.CANCELLED, phase)
        assertEquals(0, engineOpens)
        assertEquals(1, leasesReleased)
    }

    @Test fun failurePromotingStaleStartDoesNotFailOrStopQueuedReservation() = exercise {
        val old = request(4)
        controller.cancel(old)
        val retry = request(5)
        failPromotion = true
        commands.start(old, 4)
        assertEquals(listOf(4), stopAttempts)
        assertEquals(0, demotions)
        assertEquals(1, leasesReleased)
        assertEquals(TranslationPhase.STARTING, phase)
        failPromotion = false
        commands.start(retry, 5)
        drain()
        finish()
        assertEquals(TranslationPhase.COMPLETE, phase)
        assertEquals(2, leasesReleased)
    }

    @Test fun promotionFailureReleasesReservationAndNextStartCanTranslate() = exercise {
        val failed = request(20)
        failPromotion = true
        commands.start(failed, 20)
        assertEquals(TranslationPhase.START_FAILED, phase)
        assertEquals(0, engineOpens)
        assertEquals(1, leasesReleased)
        assertFalse(slot.state.value.inUse)
        assertEquals(listOf(20), stopAttempts)
        failPromotion = false
        val retry = request(21)
        commands.start(retry, 21)
        drain()
        finish()
        assertEquals(TranslationPhase.COMPLETE, phase)
        assertEquals(1, engineOpens)
        assertEquals(1, engineCloses)
        assertEquals(2, leasesReleased)
    }

    @Test fun missingOrRejectedAndroidStartDoesNotOrphanReservation() = exercise {
        controller.request("first") { throw SecurityException("disabled") }
        assertEquals(TranslationPhase.START_FAILED, phase)
        assertEquals(1, leasesReleased)
        controller.request("second") { false }
        assertEquals(TranslationPhase.START_FAILED, phase)
        assertEquals(2, leasesReleased)
        val missing = request(40)
        drain()
        assertEquals(TranslationPhase.STARTING, phase)
        deadline.complete(Unit)
        drain()
        assertEquals(TranslationPhase.START_FAILED, phase)
        assertEquals(3, leasesReleased)
        assertEquals(0, engineOpens)
        commands.start(missing, 40)
        assertEquals(listOf<Long?>(null), promotions)
        assertEquals(listOf(40), stopAttempts)
        assertEquals(3, leasesReleased)
    }

    @Test fun sharedModelSlotRejectsSafResultAndRemovalWhileStartingButRespectsImportAlreadyUnderway() = exercise {
        val first = request(1)
        assertEquals(TranslationPhase.STARTING, phase)
        assertTrue(slot.state.value.inUse)
        assertFalse(slot.state.value.canImport)
        assertFalse(slot.state.value.canRemove)
        // A picker opened before admission may deliver its URI at this point.
        slot.importModel(Any(), { error("Refused SAF URI must not be opened") })
        slot.removeModel()
        assertEquals(0, work.size)
        controller.cancel(first)
        assertFalse(slot.state.value.inUse)
        slot.importModel(Any(), { byteArrayOf(1).inputStream() })
        assertTrue(slot.state.value.operation is ModelOperation.Copying)
        assertNull(controller.reserve("import is already running"))
        work.drain()
        drain()
        assertEquals(1, imports)
        assertEquals(0, removals)
        assertNotNull(controller.reserve("model verified again"))
    }

    @Test fun cancellationAfterPromotionKeepsLeaseUntilNativeCloseAndStopsLatestCommand() = exercise {
        val id = request(31)
        commands.start(id, 31)
        drain()
        lastRequested = 32
        commands.cancel(id, 32)
        drain()
        assertEquals(TranslationPhase.CANCELLING, phase)
        assertEquals(0, leasesReleased)
        assertEquals(1, engineCloses)
        assertTrue(slot.state.value.inUse)
        assertTrue(stopAttempts.isEmpty())
        close.complete(Unit)
        drain()
        assertEquals(TranslationPhase.CANCELLED, phase)
        assertEquals(1, leasesReleased)
        assertEquals(listOf(32), stopAttempts)
        assertFalse(slot.state.value.inUse)
    }

    @Test fun destructionOnlyInterruptsTheOwnedJobAndWaitsForNativeClose() = exercise {
        val id = request(55)
        commands.start(id, 55)
        drain()
        commands.destroy()
        drain()
        assertEquals(TranslationPhase.CANCELLING, phase)
        assertEquals(0, leasesReleased)
        assertEquals(1, engineCloses)
        close.complete(Unit)
        drain()
        assertEquals(TranslationPhase.INTERRUPTED, phase)
        assertEquals(1, leasesReleased)
        assertTrue(stopAttempts.isEmpty()) // The platform has already destroyed the service.
        assertNotNull(controller.reserve("retry"))
    }

    private fun exercise(block: Fixture.() -> Unit) {
        val f = Fixture()
        try { f.block() } finally { f.close.complete(Unit); f.scope.cancel(); f.drain() }
    }

    private class Fixture {
        private val main = Queue()
        val work = Queue()
        val deadline = CompletableDeferred<Unit>()
        val close = CompletableDeferred<Unit>()
        private val complete = CompletableDeferred<Unit>()
        val scope = CoroutineScope(SupervisorJob() + main)
        var imports = 0
        var removals = 0
        val slot = ModelSlot({ object : ModelStorage {
            override fun recover() = ModelPresence.VERIFIED
            override fun importModel(open: () -> InputStream, cancellation: ImportCancellation, progress: (Long) -> Unit) {
                open().use { it.read() }
                imports++
            }
            override fun remove() { removals++ }
        } }, HY_MT3_MOBILE_MODEL, work, main)
        var leasesReleased = 0
        var engineOpens = 0
        var engineCloses = 0
        val controller = TranslationController(scope, awaitStartDeadline = { deadline.await() }) {
            slot.acquireVerifiedModel()?.let { lease ->
                TranslationResources(AutoCloseable { leasesReleased++; lease.close() }) {
                    engineOpens++
                    object : TranslationEngine {
                        val info = LoadedEngine("CPU", "test", "fixture.gguf", 1)
                        override suspend fun load(): LoadedEngine = info
                        override suspend fun translate(request: SegmentRequest, onPrepared: (Int) -> Unit,
                            onProgress: (GenerationProgress) -> Unit, emit: (String) -> Unit): SegmentResult {
                            onPrepared(12)
                            complete.await()
                            emit("Bonjour")
                            return SegmentResult(GenerationEnd.COMPLETE, 12, 1, 120, null, info)
                        }
                        override suspend fun close() { engineCloses++; close.await() }
                    }
                }
            }
        }
        var lastRequested = 0
        var failPromotion = false
        var demotions = 0
        val promotions = mutableListOf<Long?>()
        val stopAttempts = mutableListOf<Int>()
        val commands = ForegroundTranslationCommands(controller,
            promote = { id -> promotions += id; if (failPromotion) throw SecurityException("promotion refused") },
            stopIfLatest = { startId -> stopAttempts += startId; startId == lastRequested },
            removeNotification = { demotions++ },
            observe = {},
            stopObserving = {},
        )
        val phase get() = controller.state.value.phase
        init { work.drain(); main.drain() }
        fun request(startId: Int): Long {
            lastRequested = startId
            return checkNotNull(controller.request("Source") { true })
        }
        fun drain() = main.drain()
        fun finish() { complete.complete(Unit); close.complete(Unit); drain() }
    }

    private class Queue : CoroutineDispatcher(), Executor {
        private val tasks = ArrayDeque<Runnable>()
        val size get() = tasks.size
        override fun execute(command: Runnable) { tasks.addLast(command) }
        override fun dispatch(context: CoroutineContext, block: Runnable) { execute(block) }
        fun drain() { while (tasks.isNotEmpty()) tasks.removeFirst().run() }
    }
}
