package org.babelquill.mobile

import kotlin.coroutines.CoroutineContext
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.cancel
import kotlinx.coroutines.withContext
import org.junit.Assert.*
import org.junit.Test

class InferenceTaskTest {
    @Test fun cancellingBeforeFirstDispatchReturnsToIdleAndAllowsAnotherRun() {
        val dispatcher = QueuedDispatcher()
        val scope = CoroutineScope(dispatcher)
        try {
            val task = InferenceTask(scope)
            var runs = 0
            var cancellations = 0
            task.start({ cancellations++ }) { runs++ }
            assertNotNull(task.current.value)
            task.cancel()
            dispatcher.drain()
            assertEquals(0, runs)
            assertEquals(1, cancellations)
            assertNull(task.current.value)

            task.start({ cancellations++ }) { runs++ }
            dispatcher.drain()
            assertEquals(1, runs)
            assertEquals(1, cancellations)
            assertNull(task.current.value)
        } finally { scope.cancel() }
    }

    @Test fun cancellingAfterStartKeepsTaskActiveUntilCleanupCompletes() {
        val dispatcher = QueuedDispatcher()
        val scope = CoroutineScope(dispatcher)
        val close = CompletableDeferred<Unit>()
        try {
            val task = InferenceTask(scope)
            var cancellations = 0
            var released = false
            task.start({ cancellations++ }) {
                try { awaitCancellation() } finally {
                    withContext(NonCancellable) {
                        close.await()
                        released = true
                    }
                }
            }
            dispatcher.drain()
            task.cancel()
            dispatcher.drain()
            assertNotNull(task.current.value)
            assertEquals(0, cancellations)
            assertFalse(released)

            close.complete(Unit)
            dispatcher.drain()
            assertTrue(released)
            assertNull(task.current.value)
            assertEquals(1, cancellations)
        } finally {
            close.complete(Unit)
            scope.cancel()
            dispatcher.drain()
        }
    }

    private class QueuedDispatcher : CoroutineDispatcher() {
        private val queue = ArrayDeque<Runnable>()
        override fun dispatch(context: CoroutineContext, block: Runnable) { queue.addLast(block) }
        fun drain() { while (queue.isNotEmpty()) queue.removeFirst().run() }
    }
}
