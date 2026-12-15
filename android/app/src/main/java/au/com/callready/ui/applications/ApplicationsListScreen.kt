package au.com.callready.ui.applications

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import au.com.callready.R
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.ui.theme.CallReadyTheme
import java.time.Instant
import java.time.LocalDate

/** Stateful applications list route backed by [ApplicationsListViewModel]. */
@Composable
fun ApplicationsListRoute(
    onOpenApplication: (String) -> Unit,
    onOpenAccount: () -> Unit,
    modifier: Modifier = Modifier,
    viewModel: ApplicationsListViewModel = hiltViewModel(),
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    ApplicationsListScreen(
        uiState = uiState,
        onSelectFilter = viewModel::selectFilter,
        onOpenApplication = onOpenApplication,
        onOpenAccount = onOpenAccount,
        modifier = modifier,
    )
}

/** Stateless read-only applications list screen (CR-01). */
@Composable
fun ApplicationsListScreen(
    uiState: ApplicationsListUiState,
    onSelectFilter: (ApplicationFilter) -> Unit,
    onOpenApplication: (String) -> Unit,
    onOpenAccount: () -> Unit,
    modifier: Modifier = Modifier,
) {
    if (uiState.isLoading) {
        Box(
            modifier = modifier.fillMaxSize(),
            contentAlignment = Alignment.Center,
        ) {
            CircularProgressIndicator()
        }
        return
    }

    Column(modifier = modifier.fillMaxSize()) {
        CacheFreshnessHeader(
            lastSyncedAt = uiState.lastSyncedAt,
            totalCachedCount = uiState.totalCachedCount,
            liveCount = uiState.liveCount,
        )

        FilterChipsRow(
            selectedFilter = uiState.selectedFilter,
            onSelectFilter = onSelectFilter,
        )

        when (val emptyReason = uiState.emptyReason) {
            ApplicationsEmptyReason.NEVER_SYNCED -> EmptyStatePane(
                title = stringResource(R.string.applications_empty_never_synced_title),
                body = stringResource(R.string.applications_empty_never_synced_body),
                actionLabel = stringResource(R.string.applications_go_to_account),
                onAction = onOpenAccount,
                isPrimaryAction = true,
            )
            ApplicationsEmptyReason.SYNCED_EMPTY -> EmptyStatePane(
                title = stringResource(R.string.applications_empty_synced_title),
                body = stringResource(R.string.applications_empty_synced_body),
                actionLabel = null,
                onAction = null,
                isPrimaryAction = false,
            )
            ApplicationsEmptyReason.NO_FILTER_MATCH -> EmptyStatePane(
                title = stringResource(R.string.applications_empty_no_match_title),
                body = stringResource(R.string.applications_empty_no_match_body),
                actionLabel = stringResource(R.string.applications_show_all),
                onAction = { onSelectFilter(ApplicationFilter.All) },
                isPrimaryAction = false,
            )
            null -> LazyColumn(
                modifier = Modifier
                    .fillMaxSize()
                    .testTag("applications_list"),
                contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                items(
                    items = uiState.applications,
                    key = { it.id },
                ) { application ->
                    ApplicationListCard(
                        application = application,
                        onClick = { onOpenApplication(application.id) },
                    )
                }
            }
        }
    }
}

@Composable
private fun CacheFreshnessHeader(
    lastSyncedAt: Instant?,
    totalCachedCount: Int,
    liveCount: Int,
) {
    Surface(
        modifier = Modifier.fillMaxWidth(),
        color = MaterialTheme.colorScheme.surfaceContainerLow,
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 16.dp, vertical = 10.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = lastSyncedAt?.let {
                    stringResource(R.string.applications_last_synced, formatApplicationTimestamp(it))
                } ?: stringResource(R.string.applications_never_synced),
                modifier = Modifier.weight(1f),
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            if (totalCachedCount > 0) {
                Text(
                    text = pluralStringResource(
                        R.plurals.applications_count_summary,
                        totalCachedCount,
                        totalCachedCount,
                        liveCount,
                    ),
                    modifier = Modifier.padding(start = 12.dp),
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

@Composable
private fun FilterChipsRow(
    selectedFilter: ApplicationFilter,
    onSelectFilter: (ApplicationFilter) -> Unit,
) {
    val filters: List<Triple<ApplicationFilter, String, String>> = buildList {
        add(Triple(ApplicationFilter.All, stringResource(R.string.applications_filter_all), "filter_chip_all"))
        add(Triple(ApplicationFilter.Live, stringResource(R.string.applications_filter_live), "filter_chip_live"))
        ApplicationStatus.entries.forEach { status ->
            add(
                Triple(
                    ApplicationFilter.ByStatus(status),
                    stringResource(status.labelRes()),
                    "filter_chip_${status.storedValue}",
                ),
            )
        }
    }

    LazyRow(
        modifier = Modifier
            .fillMaxWidth()
            .testTag("filter_chips_row"),
        contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        items(
            items = filters,
            key = { it.third },
        ) { (filter, label, tag) ->
            FilterChip(
                selected = selectedFilter == filter,
                onClick = { onSelectFilter(filter) },
                label = { Text(label) },
                modifier = Modifier.testTag(tag),
            )
        }
    }
}

@Composable
private fun ApplicationListCard(
    application: ApplicationEntity,
    onClick: () -> Unit,
) {
    val roleTitle = application.roleTitle.ifBlank {
        stringResource(R.string.application_untitled_role)
    }
    val employer = application.employer.ifBlank {
        stringResource(R.string.application_unknown_employer)
    }
    val roleType = application.roleType?.takeIf { it.isNotBlank() }
    val nextStep = application.nextStep?.takeIf { it.isNotBlank() }
    val nextStepSummary = when {
        nextStep != null && application.nextStepDue != null -> stringResource(
            R.string.application_next_step_with_due,
            nextStep,
            formatApplicationDate(application.nextStepDue),
        )
        nextStep != null -> stringResource(R.string.application_next_step_only, nextStep)
        application.nextStepDue != null -> stringResource(
            R.string.application_next_step_due_only,
            formatApplicationDate(application.nextStepDue),
        )
        else -> null
    }

    Card(
        onClick = onClick,
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surfaceContainer,
        ),
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.Top,
            ) {
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .padding(end = 12.dp),
                    verticalArrangement = Arrangement.spacedBy(2.dp),
                ) {
                    Text(
                        text = roleTitle,
                        style = MaterialTheme.typography.titleMedium,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Text(
                        text = employer,
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                ApplicationStatusBadge(status = application.status)
            }

            if (roleType != null || application.appliedOn != null) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    if (application.appliedOn != null) {
                        Text(
                            text = stringResource(
                                R.string.application_applied_on_value,
                                formatApplicationDate(application.appliedOn),
                            ),
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                    if (roleType != null) {
                        Text(
                            text = roleType,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                }
            }

            if (nextStepSummary != null) {
                Text(
                    text = nextStepSummary,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
    }
}

@Composable
private fun EmptyStatePane(
    title: String,
    body: String,
    actionLabel: String?,
    onAction: (() -> Unit)?,
    isPrimaryAction: Boolean,
) {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .padding(24.dp),
        contentAlignment = Alignment.Center,
    ) {
        Column(
            modifier = Modifier.verticalScroll(rememberScrollState()),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(
                text = title,
                style = MaterialTheme.typography.titleMedium,
                textAlign = TextAlign.Center,
            )
            Text(
                text = body,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                textAlign = TextAlign.Center,
            )
            if (actionLabel != null && onAction != null) {
                if (isPrimaryAction) {
                    Button(onClick = onAction) {
                        Text(actionLabel)
                    }
                } else {
                    OutlinedButton(onClick = onAction) {
                        Text(actionLabel)
                    }
                }
            }
        }
    }
}

@Preview(showBackground = true)
@Composable
private fun ApplicationsListScreenPreview() {
    CallReadyTheme {
        ApplicationsListScreen(
            uiState = ApplicationsListUiState(
                isLoading = false,
                selectedFilter = ApplicationFilter.All,
                applications = listOf(
                    ApplicationEntity(
                        id = "app-1",
                        roleTitle = "Graduate Data Analyst",
                        employer = "Example Health Pty Ltd",
                        roleType = "Graduate",
                        status = ApplicationStatus.INTERVIEW,
                        appliedOn = LocalDate.of(2026, 11, 20),
                        nextStep = "Panel interview",
                        nextStepDue = LocalDate.of(2026, 12, 5),
                        createdAt = Instant.parse("2026-11-20T01:00:00Z"),
                        updatedAt = Instant.parse("2026-11-22T01:00:00Z"),
                    ),
                ),
                totalCachedCount = 1,
                liveCount = 1,
                lastSyncedAt = Instant.parse("2026-12-08T08:30:00Z"),
                emptyReason = null,
            ),
            onSelectFilter = {},
            onOpenApplication = {},
            onOpenAccount = {},
        )
    }
}
