package org.babelquill.mobile

import androidx.annotation.StringRes
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.text.NumberFormat
import org.babelquill.mobile.core.HY_MT3_MOBILE_MODEL
import org.babelquill.mobile.core.ModelImportError
import org.babelquill.mobile.core.ModelOperation
import org.babelquill.mobile.core.ModelPresence

@Composable
internal fun ModelPanel(models: ModelImportViewModel, pickModel: () -> Unit) {
    val state by models.state.collectAsStateWithLifecycle()
    val model = HY_MT3_MOBILE_MODEL
    var confirmRemove by rememberSaveable { mutableStateOf(false) }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(
            stringResource(R.string.model_heading),
            style = MaterialTheme.typography.titleLarge,
            modifier = Modifier.semantics { heading() },
        )
        Text(stringResource(R.string.model_expected, model.fileName))
        Text(stringResource(R.string.model_size, NumberFormat.getIntegerInstance().format(model.sizeBytes)))
        if (state.presence == ModelPresence.VERIFIED) {
            SelectionContainer { Text(stringResource(R.string.model_hash, model.sha256)) }
        }
        val status = when (state.operation) {
            ModelOperation.Checking -> R.string.model_checking
            ModelOperation.Removing -> R.string.model_removing
            ModelOperation.Cancelling -> R.string.model_cancelling
            is ModelOperation.Copying, ModelOperation.Idle -> when (state.presence) {
                ModelPresence.VERIFIED -> R.string.model_verified
                ModelPresence.MISSING -> R.string.model_missing
                ModelPresence.INVALID -> R.string.model_invalid
                null -> R.string.model_unknown
            }
        }
        Text(stringResource(status), Modifier.semantics { liveRegion = LiveRegionMode.Polite })
        val copy = state.operation as? ModelOperation.Copying
        if (copy != null) {
            Text(stringResource(R.string.model_progress, copy.percent))
            LinearProgressIndicator(progress = { copy.percent / 100f }, modifier = Modifier.fillMaxWidth())
            OutlinedButton(onClick = models::cancelImport) { Text(stringResource(R.string.model_cancel)) }
        }
        Button(onClick = pickModel, enabled = state.canImport) {
            Text(stringResource(if (state.presence == ModelPresence.VERIFIED) R.string.model_replace else R.string.model_import))
        }
        if (state.canVerify) {
            OutlinedButton(onClick = models::verifyModel) { Text(stringResource(R.string.model_retry_verification)) }
        }
        if (state.canRemove) {
            OutlinedButton(onClick = { confirmRemove = true }) {
                Text(stringResource(R.string.model_remove))
            }
        }
        val message = state.error?.let(::errorText)
        if (message != null) {
            Text(
                stringResource(message),
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                color = if (state.error == ModelImportError.CANCELLED) {
                    MaterialTheme.colorScheme.onSurface
                } else MaterialTheme.colorScheme.error,
            )
        }
        if (models.pickerUnavailable) {
            Text(
                stringResource(R.string.model_picker_error),
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                color = MaterialTheme.colorScheme.error,
            )
        }
    }
    if (confirmRemove && state.canRemove) {
        AlertDialog(
            onDismissRequest = { confirmRemove = false },
            title = { Text(stringResource(R.string.model_remove)) },
            text = { Text(stringResource(R.string.model_remove_message)) },
            confirmButton = {
                TextButton(onClick = { confirmRemove = false; models.removeModel() }) {
                    Text(stringResource(R.string.model_remove_confirm))
                }
            },
            dismissButton = {
                TextButton(onClick = { confirmRemove = false }) { Text(stringResource(R.string.model_cancel)) }
            },
        )
    }
}

@StringRes
private fun errorText(error: ModelImportError): Int = when (error) {
    ModelImportError.WRONG_SIZE -> R.string.model_error_size
    ModelImportError.WRONG_HASH -> R.string.model_error_hash
    ModelImportError.CANCELLED -> R.string.model_cancelled
    ModelImportError.NO_SPACE -> R.string.model_error_space
    ModelImportError.ACCESS_DENIED -> R.string.model_error_access
    ModelImportError.SOURCE_IO -> R.string.model_error_source
    ModelImportError.STORAGE_IO -> R.string.model_error_storage
}
