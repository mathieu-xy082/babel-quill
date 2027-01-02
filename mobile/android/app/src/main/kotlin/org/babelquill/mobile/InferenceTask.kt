package org.babelquill.mobile

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

/** Owns one inference Job in the panel's UI scope. Call start and cancel on the UI. */
internal class InferenceTask(private val scope: CoroutineScope) {
    private val job = MutableStateFlow<Job?>(null)
    val current = job.asStateFlow()

    fun start(onCancelled: () -> Unit, block: suspend CoroutineScope.() -> Unit) {
        if (job.value != null) return
        val next = scope.launch(start = CoroutineStart.LAZY, block = block)
        job.value = next
        // The body may never be dispatched. Completion also waits for its resource cleanup.
        next.invokeOnCompletion { cause ->
            // Return to the UI; if the scope has been disposed there is no panel to update.
            scope.launch {
                if (job.value === next) {
                    job.value = null
                    if (cause is CancellationException) onCancelled()
                }
            }
        }
        next.start()
    }

    fun cancel() { job.value?.cancel() }
}
