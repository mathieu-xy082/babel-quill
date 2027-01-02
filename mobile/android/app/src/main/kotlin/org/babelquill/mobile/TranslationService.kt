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
import java.util.UUID
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

internal const val TRANSLATION_CHANNEL = "local_translation"

/** Owns foreground execution, not the UI. No source or output travels through an Intent. */
class TranslationService : Service() {
    private var updates: Job? = null
    private val manager get() = getSystemService(NotificationManager::class.java)
    private val controller get() = ModelImportViewModel.translations(application)
    private val commands by lazy {
        ForegroundTranslationCommands(
            controller,
            promote = ::promote,
            stopIfLatest = ::stopSelfResult,
            removeNotification = { stopForeground(STOP_FOREGROUND_REMOVE) },
            observe = ::observe,
            stopObserving = ::stopObserving,
        )
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val id = intent?.takeIf { it.getStringExtra(EXTRA_PROCESS) == processId }
            ?.getLongExtra(EXTRA_ID, 0) ?: 0
        when (intent?.action) {
            ACTION_CANCEL -> commands.cancel(id, startId)
            ACTION_START -> commands.start(id, startId)
            else -> commands.ignore(startId)
        }
        return START_NOT_STICKY
    }

    @Suppress("DEPRECATION") // API 31–33 start the service without the API 34 specialUse type.
    private fun promote(id: Long?) {
        manager.createNotificationChannel(NotificationChannel(TRANSLATION_CHANNEL,
            getString(R.string.engine_notification_channel), NotificationManager.IMPORTANCE_LOW))
        val initial = notification(id, TranslationPhase.STARTING, 0)
        val type = if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
            else ServiceInfo.FOREGROUND_SERVICE_TYPE_NONE
        startForeground(NOTIFICATION_ID, initial, type)
    }

    private fun observe(id: Long) {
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

    private fun notification(id: Long?, phase: TranslationPhase, tokens: Int): Notification {
        val launch = Intent(this, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        val content = PendingIntent.getActivity(this, 0, launch, PendingIntent.FLAG_IMMUTABLE)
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
        if (id != null && phase != TranslationPhase.CANCELLING && phase != TranslationPhase.CLEANING) {
            val cancel = Intent(this, TranslationService::class.java).setAction(ACTION_CANCEL)
                .setData(Uri.parse("babelquill-internal:cancel/$processId/$id"))
                .putExtra(EXTRA_PROCESS, processId).putExtra(EXTRA_ID, id)
            val action = PendingIntent.getService(this, 0, cancel, PendingIntent.FLAG_IMMUTABLE)
            builder.addAction(Notification.Action.Builder(null, getString(R.string.model_cancel), action).build())
        }
        return builder.build()
    }

    private fun stopObserving() {
        updates?.cancel()
        updates = null
    }

    override fun onTimeout(startId: Int, fgsType: Int) {
        // specialUse has no dataSync quota. Honor a matching platform stop without blocking.
        commands.timeout(startId)
    }

    override fun onDestroy() {
        commands.destroy()
        super.onDestroy()
    }

    internal companion object {
        private const val NOTIFICATION_ID = 30
        private const val ACTION_START = "org.babelquill.mobile.START_TRANSLATION"
        private const val ACTION_CANCEL = "org.babelquill.mobile.CANCEL_TRANSLATION"
        private const val EXTRA_ID = "translation_id"
        private const val EXTRA_PROCESS = "translation_process"
        // A notification action left over from a dead process must not cancel a new job.
        private val processId = UUID.randomUUID().toString()

        @MainThread
        fun start(application: Application, source: String) {
            val controller = ModelImportViewModel.translations(application)
            controller.request(source) { id ->
                val intent = Intent(application, TranslationService::class.java).setAction(ACTION_START).putExtra(EXTRA_ID, id)
                    .putExtra(EXTRA_PROCESS, processId)
                application.startForegroundService(intent) != null
            }
        }
    }
}
