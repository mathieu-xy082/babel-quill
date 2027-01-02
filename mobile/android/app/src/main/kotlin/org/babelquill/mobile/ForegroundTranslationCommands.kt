package org.babelquill.mobile

/** Main-thread service protocol, separate from Android plumbing so delivery order is testable. */
internal class ForegroundTranslationCommands(
    private val controller: TranslationController,
    private val promote: (Long?) -> Unit,
    private val stopIfLatest: (Int) -> Boolean,
    private val removeNotification: () -> Unit,
    private val observe: (Long) -> Unit,
    private val stopObserving: () -> Unit,
) {
    private var latestStartId: Int? = null
    private var owner: Long? = null

    fun start(id: Long, startId: Int) {
        latestStartId = startId
        if (owner != null) return // Already foreground; never replace the active job or notification.
        val current = controller.isWaitingForStart(id)
        try {
            // Even a cancelled start can require foreground promotion on delivery. Use a neutral
            // notification with no cancel action; never start the engine for that command.
            promote(id.takeIf { current })
        } catch (_: RuntimeException) {
            retireIfIdle()
            if (current) controller.startFailed(id)
            return
        }
        if (!current) {
            retireIfIdle()
            return
        }
        owner = id
        if (!controller.begin(id) { finished(id) }) finished(id)
        if (owner == id) observe(id)
    }

    fun cancel(id: Long, startId: Int) {
        latestStartId = startId
        if (owner == id) controller.cancel(id)
        else retireIfIdle()
    }

    fun ignore(startId: Int) {
        latestStartId = startId
        retireIfIdle()
    }

    fun timeout(startId: Int) {
        if (latestStartId != startId) return
        val id = owner
        if (id != null) {
            controller.cancel(id, timedOut = true)
            finished(id)
        } else retireIfIdle()
    }

    fun destroy() {
        val id = owner
        owner = null
        latestStartId = null
        stopObserving()
        if (id != null) controller.cancel(id, interrupted = true)
    }

    private fun finished(id: Long) {
        if (owner != id) return
        owner = null
        stopObserving()
        retireIfIdle()
    }

    private fun retireIfIdle() {
        val startId = latestStartId ?: return
        // The system can already have assigned a newer startId that is not delivered yet.
        // If so, leave the foreground state alone and let that delivery take ownership.
        if (owner == null && stopIfLatest(startId)) {
            latestStartId = null
            removeNotification()
        }
    }
}
