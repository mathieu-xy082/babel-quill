package org.babelquill.mobile

import android.app.Application
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.Uri
import android.os.Build
import android.os.IBinder
import androidx.annotation.MainThread
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

internal const val TRANSLATION_CHANNEL = "local_translation"

/** Owns foreground execution, not the UI. No source or output travels through an Intent. */
class TranslationService : Service() {
    private var activeId: Long? = null
    private var updates: Job? = null
    private val manager get() = getSystemService(NotificationManager::class.java)
    private val controller get() = ModelImportViewModel.translations(application)

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val id = intent?.getLongExtra(EXTRA_ID, 0) ?: 0
        when (intent?.action) {
            ACTION_CANCEL -> {
                if (activeId == id) controller.cancel(id)
                if (activeId == null) stopSelf(startId)
            }
            ACTION_START -> if (activeId == null) promote(id)
            else -> if (activeId == null) stopSelf(startId)
        }
        return START_NOT_STICKY
    }

    private fun promote(id: Long) {
        // Satisfy the foreground start promptly, even if the request was cancelled before delivery.
        try {
            manager.createNotificationChannel(NotificationChannel(TRANSLATION_CHANNEL,
                getString(R.string.engine_notification_channel), NotificationManager.IMPORTANCE_LOW))
            val initial = notification(id, TranslationPhase.STARTING, 0)
            if (Build.VERSION.SDK_INT >= 34) {
                startForeground(NOTIFICATION_ID, initial, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE)
            } else {
                startForeground(NOTIFICATION_ID, initial, ServiceInfo.FOREGROUND_SERVICE_TYPE_NONE)
            }
        } catch (_: RuntimeException) {
            controller.startFailed(id)
            stopSelf()
            return
        }
        activeId = id
        if (!controller.begin(id) { retire(id) }) {
            retire(id)
            return
        }
        // Only bounded, generic progress is sent to Android. Avoid an IPC call for every token.
        updates = CoroutineScope(Dispatchers.Main.immediate).launch {
            var previous: Pair<TranslationPhase, Int>? = null
            while (isActive) {
                val state = controller.state.value
                if (state.id != id || !state.phase.busy) break
                val progress = state.phase to state.tokens
                if (progress != previous) {
                    postProgressNotification({ manager.areNotificationsEnabled() }) {
                        manager.notify(NOTIFICATION_ID, notification(id, progress.first, progress.second))
                    }
                    previous = progress
                }
                delay(750)
            }
        }
    }

    private fun notification(id: Long, phase: TranslationPhase, tokens: Int): Notification {
        val launch = Intent(this, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        val content = PendingIntent.getActivity(this, 0, launch, PendingIntent.FLAG_IMMUTABLE)
        val cancel = Intent(this, TranslationService::class.java).setAction(ACTION_CANCEL)
            .setData(Uri.parse("babelquill-internal:cancel/$id")).putExtra(EXTRA_ID, id)
        val action = PendingIntent.getService(this, 0, cancel, PendingIntent.FLAG_IMMUTABLE)
        val generating = phase == TranslationPhase.GENERATING && tokens > 0
        val message = if (generating) getString(R.string.engine_budget, tokens, OUTPUT_BUDGET)
            else getString(phase.message(null) ?: R.string.engine_starting)
        val builder = Notification.Builder(this, TRANSLATION_CHANNEL)
            .setSmallIcon(android.R.drawable.stat_notify_sync)
            .setContentTitle(getString(R.string.engine_notification_title))
            .setContentText(message)
            .setContentIntent(content)
            .setOnlyAlertOnce(true)
            .setOngoing(true)
            .setShowWhen(false)
            .setVisibility(Notification.VISIBILITY_SECRET)
            .setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE)
            .setProgress(if (generating) OUTPUT_BUDGET else 0, if (generating) tokens else 0, !generating)
        if (phase != TranslationPhase.CANCELLING && phase != TranslationPhase.CLEANING) {
            builder.addAction(Notification.Action.Builder(null, getString(R.string.model_cancel), action).build())
        }
        return builder.build()
    }

    private fun retire(id: Long) {
        if (activeId != id) return
        activeId = null
        updates?.cancel()
        updates = null
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    override fun onTimeout(startId: Int, fgsType: Int) {
        // specialUse has no dataSync quota. Honor a platform stop without waiting for native cleanup.
        activeId?.let { controller.cancel(it, timedOut = true); retire(it) }
    }

    override fun onDestroy() {
        activeId?.let { controller.cancel(it, interrupted = true) }
        updates?.cancel()
        activeId = null
        super.onDestroy()
    }

    internal companion object {
        private const val NOTIFICATION_ID = 30
        private const val ACTION_START = "org.babelquill.mobile.START_TRANSLATION"
        private const val ACTION_CANCEL = "org.babelquill.mobile.CANCEL_TRANSLATION"
        private const val EXTRA_ID = "translation_id"

        @MainThread
        fun start(application: Application, source: String) {
            val controller = ModelImportViewModel.translations(application)
            val id = controller.reserve(source) ?: return
            try {
                val intent = Intent(application, TranslationService::class.java).setAction(ACTION_START).putExtra(EXTRA_ID, id)
                if (application.startForegroundService(intent) == null) controller.startFailed(id)
            } catch (_: IllegalStateException) {
                controller.startFailed(id)
            } catch (_: SecurityException) {
                controller.startFailed(id)
            }
        }
    }
}
