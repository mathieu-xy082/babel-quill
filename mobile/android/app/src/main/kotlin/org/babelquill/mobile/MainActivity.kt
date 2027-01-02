package org.babelquill.mobile

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModelProvider
import org.babelquill.mobile.core.isMobileTarget

class MainActivity : ComponentActivity() {
    private val modelProvider = lazy { ViewModelProvider(this)[ModelImportViewModel::class.java] }
    private val models by modelProvider
    private val pickModel = registerForActivityResult(LocalDocument()) { uri ->
        if (uri != null) models.importModel(uri)
    }

    override fun onStop() {
        if (!isChangingConfigurations && modelProvider.isInitialized()) models.stopOwnedImport()
        super.onStop()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val supported = isMobileTarget(
            Build.VERSION.SDK_INT,
            BuildConfig.MIN_SUPPORTED_SDK,
            Build.SUPPORTED_ABIS.toList(),
        )
        setContent {
            val colors = if (isSystemInDarkTheme()) darkColorScheme() else lightColorScheme()
            MaterialTheme(colorScheme = colors) {
                Scaffold { insets ->
                    Column(
                        modifier = Modifier
                            .fillMaxSize()
                            .padding(insets)
                            .verticalScroll(rememberScrollState())
                            .padding(24.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Text(
                            text = stringResource(R.string.app_name),
                            style = MaterialTheme.typography.headlineMedium,
                            modifier = Modifier.semantics { heading() },
                        )
                        Text(
                            text = if (supported) {
                                stringResource(R.string.startup_ready)
                            } else {
                                stringResource(R.string.startup_unsupported, BuildConfig.MIN_SUPPORTED_SDK)
                            },
                            style = MaterialTheme.typography.bodyLarge,
                        )
                        if (supported) {
                            ModelPanel(models) {
                                // Providers do not agree on a GGUF MIME type; verification is byte-based.
                                try {
                                    models.pickerOpened()
                                    pickModel.launch(arrayOf("*/*"))
                                } catch (_: ActivityNotFoundException) {
                                    models.pickerFailed()
                                } catch (_: SecurityException) {
                                    models.pickerFailed()
                                }
                            }
                            InferencePanel(models, application) { source ->
                                // Reserve/start only from a foreground user gesture, never on reattachment.
                                if (lifecycle.currentState.isAtLeast(androidx.lifecycle.Lifecycle.State.STARTED)) {
                                    TranslationService.start(application, source)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

private class LocalDocument : ActivityResultContracts.OpenDocument() {
    override fun createIntent(context: Context, input: Array<String>): Intent =
        super.createIntent(context, input).addCategory(Intent.CATEGORY_OPENABLE)
            .putExtra(Intent.EXTRA_LOCAL_ONLY, true)
}
