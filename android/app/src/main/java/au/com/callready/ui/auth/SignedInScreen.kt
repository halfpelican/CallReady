package au.com.callready.ui.auth

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import au.com.callready.R
import au.com.callready.data.sync.SyncUiError
import au.com.callready.data.sync.SyncUiStatus
import au.com.callready.ui.theme.CallReadyTheme
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle

/** Signed-in status screen showing device, server, sync status, outbox count and sign-out. */
@Composable
fun SignedInScreen(
    uiState: AuthUiState.SignedIn,
    onSyncNow: () -> Unit,
    onRequestSignOut: () -> Unit,
    onDismissSignOutConfirmation: () -> Unit,
    onConfirmSignOut: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        Text(
            text = stringResource(R.string.app_name),
            style = MaterialTheme.typography.headlineMedium,
        )
        Text(
            text = stringResource(R.string.auth_signed_in_title),
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        Card(
            modifier = Modifier.fillMaxWidth(),
            colors = CardDefaults.cardColors(
                containerColor = MaterialTheme.colorScheme.surfaceVariant,
            ),
        ) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                LabeledValue(
                    label = stringResource(R.string.auth_device_name_label),
                    value = uiState.deviceName,
                )
                LabeledValue(
                    label = stringResource(R.string.auth_server_label),
                    value = uiState.backendBaseUrl,
                )
                LabeledValue(
                    label = stringResource(R.string.auth_last_sync_label),
                    value = uiState.lastSyncedAt?.let(::formatTimestamp)
                        ?: stringResource(R.string.auth_never_synced),
                )
                SyncStatusNote(uiState.syncStatus)
            }
        }

        if (uiState.unsentNoteCount > 0) {
            Card(
                modifier = Modifier.fillMaxWidth(),
                colors = CardDefaults.cardColors(
                    containerColor = MaterialTheme.colorScheme.secondaryContainer,
                ),
            ) {
                Text(
                    text = pluralStringResource(
                        R.plurals.auth_signed_in_unsent_notes_banner,
                        uiState.unsentNoteCount,
                        uiState.unsentNoteCount,
                    ),
                    modifier = Modifier.padding(16.dp),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSecondaryContainer,
                )
            }
        }

        val isSyncing = uiState.syncStatus is SyncUiStatus.Syncing
        Button(
            onClick = onSyncNow,
            modifier = Modifier.fillMaxWidth(),
            enabled = !isSyncing && !uiState.isSigningOut,
        ) {
            if (isSyncing) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(18.dp),
                        strokeWidth = 2.dp,
                    )
                    Text(stringResource(R.string.sync_in_progress))
                }
            } else {
                Text(stringResource(R.string.sync_now_button))
            }
        }

        OutlinedButton(
            onClick = onRequestSignOut,
            modifier = Modifier.fillMaxWidth(),
            enabled = !uiState.isSigningOut,
        ) {
            if (uiState.isSigningOut) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(18.dp),
                        strokeWidth = 2.dp,
                    )
                    Text(stringResource(R.string.auth_signing_out))
                }
            } else {
                Text(stringResource(R.string.auth_sign_out_button))
            }
        }

        Spacer(Modifier.height(4.dp))
        Text(
            text = stringResource(R.string.auth_app_version, uiState.appVersionName),
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }

    if (uiState.showSignOutConfirmation) {
        val message = if (uiState.unsentNoteCount > 0) {
            pluralStringResource(
                R.plurals.auth_sign_out_confirm_body_with_notes,
                uiState.unsentNoteCount,
                uiState.unsentNoteCount,
            )
        } else {
            stringResource(R.string.auth_sign_out_confirm_body)
        }
        AlertDialog(
            onDismissRequest = onDismissSignOutConfirmation,
            title = { Text(stringResource(R.string.auth_sign_out_confirm_title)) },
            text = { Text(message) },
            confirmButton = {
                Button(onClick = onConfirmSignOut) {
                    Text(stringResource(R.string.auth_sign_out_button))
                }
            },
            dismissButton = {
                TextButton(onClick = onDismissSignOutConfirmation) {
                    Text(stringResource(R.string.auth_cancel_button))
                }
            },
        )
    }
}

@Composable
private fun SyncStatusNote(syncStatus: SyncUiStatus) {
    val text = when (syncStatus) {
        SyncUiStatus.Idle,
        SyncUiStatus.Syncing,
        -> null
        is SyncUiStatus.RateLimited -> if (syncStatus.retryAfterSeconds > 0L) {
            val clamped = syncStatus.retryAfterSeconds.coerceAtMost(Int.MAX_VALUE.toLong()).toInt()
            pluralStringResource(
                R.plurals.sync_status_rate_limited,
                clamped,
                syncStatus.retryAfterSeconds,
            )
        } else {
            stringResource(R.string.sync_status_rate_limited_moment)
        }
        is SyncUiStatus.Failed -> when (syncStatus.error) {
            SyncUiError.TlsError -> stringResource(R.string.sync_status_failed_tls)
            SyncUiError.RedirectNotAllowed -> stringResource(R.string.sync_status_failed_redirect)
            SyncUiError.NetworkError,
            SyncUiError.InvalidPayload,
            SyncUiError.LocalStorageError,
            is SyncUiError.ServerError,
            -> stringResource(R.string.sync_status_failed)
        }
    }
    if (text != null) {
        Text(
            text = text,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun LabeledValue(
    label: String,
    value: String,
) {
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        Text(
            text = value,
            style = MaterialTheme.typography.bodyLarge,
        )
    }
}

private fun formatTimestamp(instant: Instant): String =
    DateTimeFormatter.ofLocalizedDateTime(FormatStyle.MEDIUM)
        .withZone(ZoneId.systemDefault())
        .format(instant)

@Preview(showBackground = true)
@Composable
private fun SignedInScreenPreview() {
    CallReadyTheme {
        SignedInScreen(
            uiState = AuthUiState.SignedIn(
                deviceName = "Pixel 8",
                backendBaseUrl = "https://example.com/",
                lastSyncedAt = null,
                unsentNoteCount = 1,
                appVersionName = "1.0",
                isSigningOut = false,
                showSignOutConfirmation = false,
            ),
            onSyncNow = {},
            onRequestSignOut = {},
            onDismissSignOutConfirmation = {},
            onConfirmSignOut = {},
        )
    }
}
