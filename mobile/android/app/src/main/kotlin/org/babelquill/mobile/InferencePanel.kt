package org.babelquill.mobile

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.Button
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
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.babelquill.mobile.core.*
import org.babelquill.mobile.engine.LlamaDriver

@Composable
internal fun InferencePanel(models: ModelImportViewModel) {
    val model by models.state.collectAsStateWithLifecycle()
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val scope = rememberCoroutineScope()
    // Do not save source text or translations in an Android instance-state bundle.
    var text by remember { mutableStateOf("") }
    var output by remember { mutableStateOf("") }
    var result by remember { mutableStateOf<SegmentResult?>(null) }
    var loaded by remember { mutableStateOf<LoadedEngine?>(null) }
    var status by remember { mutableStateOf<Int?>(null) }
    var engine by remember { mutableStateOf<SegmentEngine?>(null) }
    var task by remember { mutableStateOf<Job?>(null) }
    DisposableEffect(lifecycle) {
        val listener = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_STOP) task?.cancel()
        }
        lifecycle.addObserver(listener)
        onDispose { lifecycle.removeObserver(listener); task?.cancel() }
    }

    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(stringResource(R.string.engine_heading), style = MaterialTheme.typography.titleLarge)
        OutlinedTextField(text, { if (it.length <= 16_384) text = it }, Modifier.fillMaxWidth(),
            label = { Text(stringResource(R.string.engine_input)) }, enabled = task == null)
        Button(enabled = model.presence == ModelPresence.VERIFIED && model.canImport && task == null && text.isNotBlank(),
            onClick = {
                val source = text
                val job = scope.launch(start = kotlinx.coroutines.CoroutineStart.LAZY) {
                    val (path, lease) = models.useVerifiedCopy() ?: run {
                        task = null
                        return@launch
                    }
                    val session = SegmentEngine(LlamaDriver(path))
                    engine = session
                    loaded = null
                    result = null
                    output = ""
                    status = R.string.engine_loading
                    try {
                        loaded = session.load()
                        status = R.string.engine_translating
                        // Callbacks run on the worker; the main dispatcher owns UI state.
                        val operation = currentCoroutineContext()[Job]
                        result = session.translate(SegmentRequest(source, "ru", "fr", 256)) { chunk ->
                            scope.launch {
                                if (operation?.isCancelled == false && engine === session) output += chunk
                            }
                        }
                        status = when (result?.end) {
                            GenerationEnd.COMPLETE -> R.string.engine_complete
                            GenerationEnd.OUTPUT_LIMIT -> R.string.engine_limited
                            else -> R.string.engine_cancelled
                        }
                    } catch (failure: EngineException) {
                        status = when (failure.reason) {
                            EngineFailure.CONTEXT -> R.string.engine_context
                            EngineFailure.LOAD -> R.string.engine_load_error
                            else -> R.string.engine_failed
                        }
                    } catch (cancelled: CancellationException) {
                        status = R.string.engine_cancelled
                        if (currentCoroutineContext()[Job]?.isCancelled == true) throw cancelled
                    } finally {
                        try {
                            session.close()
                        } finally {
                            withContext(NonCancellable) {
                                lease.close()
                                engine = null
                                task = null
                            }
                        }
                    }
                }
                task = job
                job.start()
            }) { Text(stringResource(R.string.engine_run)) }
        if (task != null) {
            OutlinedButton(onClick = { task?.cancel() }) { Text(stringResource(R.string.model_cancel)) }
        }
        status?.let { Text(stringResource(it), Modifier.semantics { liveRegion = LiveRegionMode.Polite }) }
        if (output.isNotEmpty()) SelectionContainer { Text(output) }
        loaded?.let { info ->
            Text(stringResource(R.string.engine_identity, info.backend, info.version, info.model))
            val number = NumberFormat.getNumberInstance().apply { maximumFractionDigits = 2 }
            Text(stringResource(R.string.engine_load_ms, number.format(info.loadNanos / 1e6)))
            result?.let { metrics ->
                val unavailable = stringResource(R.string.engine_n_a)
                Text(stringResource(R.string.engine_tokens, metrics.promptTokens, metrics.outputTokens))
                Text(stringResource(R.string.engine_timing,
                    metrics.ttftNanos?.let { number.format(it / 1e6) } ?: unavailable,
                    metrics.tokensPerSecond?.let { number.format(it) } ?: unavailable))
            }
        }
    }
}
