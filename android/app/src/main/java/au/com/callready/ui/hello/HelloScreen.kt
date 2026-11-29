package au.com.callready.ui.hello

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import au.com.callready.R
import au.com.callready.ui.theme.CallReadyTheme

/** Stateful entry point: gets its ViewModel from Hilt and observes its state. */
@Composable
fun HelloRoute(
    modifier: Modifier = Modifier,
    viewModel: HelloViewModel = hiltViewModel(),
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    HelloScreen(uiState = uiState, modifier = modifier)
}

/** Stateless UI: draws whatever [uiState] it is given. Previewable without Hilt. */
@Composable
fun HelloScreen(
    uiState: HelloUiState,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier
            .fillMaxSize()
            .padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(
            text = stringResource(R.string.app_name),
            style = MaterialTheme.typography.headlineMedium,
        )
        Spacer(Modifier.height(8.dp))
        Text(
            text = stringResource(R.string.hello_tagline),
            style = MaterialTheme.typography.bodyLarge,
            textAlign = TextAlign.Center,
        )
        Spacer(Modifier.height(24.dp))
        when (uiState) {
            HelloUiState.Loading -> CircularProgressIndicator()
            is HelloUiState.Ready -> Text(
                text = stringResource(R.string.hello_version, uiState.versionName),
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

@Preview(showBackground = true)
@Composable
private fun HelloScreenReadyPreview() {
    CallReadyTheme {
        HelloScreen(uiState = HelloUiState.Ready(versionName = "1.0"))
    }
}

@Preview(showBackground = true)
@Composable
private fun HelloScreenLoadingPreview() {
    CallReadyTheme {
        HelloScreen(uiState = HelloUiState.Loading)
    }
}
