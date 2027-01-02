package org.babelquill.mobile

import android.Manifest
import android.app.Application
import android.app.NotificationManager
import android.content.pm.PackageManager
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.annotation.StringRes
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.relocation.BringIntoViewRequester
import androidx.compose.foundation.relocation.bringIntoViewRequester
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.Button
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.text.NumberFormat
import org.babelquill.mobile.core.EngineFailure
import org.babelquill.mobile.core.ModelPresence

@Composable
internal fun InferencePanel(models: ModelImportViewModel, application: Application, start: (String) -> Unit) {
    val controller = remember(application) { ModelImportViewModel.translations(application) }
    val state by controller.state.collectAsStateWithLifecycle()
    val model by models.state.collectAsStateWithLifecycle()
    // Submitted source is shared in process memory; an unsubmitted draft is local to this screen.
    var text by remember(state.id) { mutableStateOf(state.source) }
    val busy = state.phase.busy
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val manager = remember(application) { application.getSystemService(NotificationManager::class.java) }
    var notificationsEnabled by remember { mutableStateOf(manager.areNotificationsEnabled()) }
    var canRequestNotifications by remember { mutableStateOf(false) }
    fun refreshNotifications() {
        notificationsEnabled = manager.areNotificationsEnabled() &&
            manager.getNotificationChannel(TRANSLATION_CHANNEL)?.importance != NotificationManager.IMPORTANCE_NONE
        canRequestNotifications = Build.VERSION.SDK_INT >= 33 &&
            application.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
    }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { refreshNotifications() }
    DisposableEffect(lifecycle) {
        val listener = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) refreshNotifications()
        }
        lifecycle.addObserver(listener)
        onDispose { lifecycle.removeObserver(listener) }
    }
    val progressView = remember { BringIntoViewRequester() }
    LaunchedEffect(busy, state.id) {
        if (busy) progressView.bringIntoView()
    }

    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(stringResource(R.string.engine_heading), style = MaterialTheme.typography.titleLarge)
        OutlinedTextField(text, { if (it.length <= MAX_SOURCE_LENGTH) text = it }, Modifier.fillMaxWidth(),
            label = { Text(stringResource(R.string.engine_input)) }, enabled = !busy)
        if (busy) {
            if (state.phase != TranslationPhase.CANCELLING && state.phase != TranslationPhase.CLEANING) {
                OutlinedButton(onClick = { controller.cancel(state.id) }) { Text(stringResource(R.string.model_cancel)) }
            }
        } else {
            Button(enabled = model.presence == ModelPresence.VERIFIED && model.canImport && text.isNotBlank(),
                onClick = { start(text) }) { Text(stringResource(R.string.engine_run)) }
        }
        val number = NumberFormat.getNumberInstance().apply { maximumFractionDigits = 2 }
        val unavailable = stringResource(R.string.engine_n_a)
        Column(Modifier.fillMaxWidth().bringIntoViewRequester(progressView),
            verticalArrangement = Arrangement.spacedBy(8.dp)) {
            state.phase.message(state.error)?.let {
                Text(stringResource(it), Modifier.semantics { liveRegion = LiveRegionMode.Polite })
            }
            if (busy) {
                if (state.phase == TranslationPhase.GENERATING && state.tokens > 0) {
                    LinearProgressIndicator(progress = { state.tokens.toFloat() / OUTPUT_BUDGET }, Modifier.fillMaxWidth())
                } else {
                    LinearProgressIndicator(Modifier.fillMaxWidth())
                }
            }
            if (state.phase == TranslationPhase.GENERATING || state.tokens > 0) {
                Text(stringResource(R.string.engine_budget, state.tokens, OUTPUT_BUDGET))
                Text(stringResource(R.string.engine_timing,
                    state.ttftNanos?.let { number.format(it / 1e6) } ?: unavailable,
                    state.tokensPerSecond?.let { number.format(it) } ?: unavailable))
            }
        }
        if (!notificationsEnabled) {
            Text(stringResource(R.string.engine_notifications_disabled))
            if (canRequestNotifications && Build.VERSION.SDK_INT >= 33) {
                OutlinedButton(onClick = { permission.launch(Manifest.permission.POST_NOTIFICATIONS) }) {
                    Text(stringResource(R.string.engine_notifications_enable))
                }
            }
        }
        if (state.output.isNotBlank()) SelectionContainer { Text(state.output) }
        state.loaded?.let { info ->
            Text(stringResource(R.string.engine_identity, info.backend, info.version, info.model))
            Text(stringResource(R.string.engine_load_ms, number.format(info.loadNanos / 1e6)))
        }
        state.promptTokens?.let { Text(stringResource(R.string.engine_tokens, it, state.tokens)) }
    }
}

@StringRes
internal fun TranslationPhase.message(error: EngineFailure?): Int? = when (this) {
    TranslationPhase.IDLE -> null
    TranslationPhase.STARTING -> R.string.engine_starting
    TranslationPhase.LOADING -> R.string.engine_loading
    TranslationPhase.PREPARING -> R.string.engine_preparing
    TranslationPhase.GENERATING -> R.string.engine_translating
    TranslationPhase.CLEANING -> R.string.engine_cleaning
    TranslationPhase.CANCELLING -> R.string.engine_cancelling
    TranslationPhase.COMPLETE -> R.string.engine_complete
    TranslationPhase.LIMIT -> R.string.engine_limited
    TranslationPhase.CANCELLED -> R.string.engine_cancelled
    TranslationPhase.START_FAILED -> R.string.engine_start_failed
    TranslationPhase.TIMEOUT, TranslationPhase.INTERRUPTED -> R.string.engine_interrupted
    TranslationPhase.ERROR -> when (error) {
        EngineFailure.CONTEXT -> R.string.engine_context
        EngineFailure.LOAD, EngineFailure.NOT_LOADED -> R.string.engine_load_error
        else -> R.string.engine_failed
    }
}
