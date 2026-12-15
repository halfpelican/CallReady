package au.com.callready.ui.applications

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import au.com.callready.R
import au.com.callready.data.applications.ApplicationDetail
import au.com.callready.data.local.entity.ApplicationEntity
import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.data.local.entity.DocumentKind
import au.com.callready.data.local.entity.LinkedDocumentEntity
import au.com.callready.data.local.entity.LinkedMeetingEntity
import au.com.callready.data.local.entity.PhoneNumberEntity
import au.com.callready.data.local.model.ContactWithPhoneNumbers
import au.com.callready.ui.theme.CallReadyTheme
import java.time.Instant
import java.time.LocalDate
import kotlinx.coroutines.launch

/** Stateful application detail route backed by [ApplicationDetailViewModel]. */
@Composable
fun ApplicationDetailRoute(
    applicationId: String,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
    viewModel: ApplicationDetailViewModel = hiltViewModel(),
) {
    val activity = LocalContext.current.findActivity()
    LaunchedEffect(applicationId) {
        viewModel.loadApplication(applicationId)
    }
    DisposableEffect(Unit) {
        onDispose {
            if (activity?.isChangingConfigurations != true) {
                viewModel.clearSelection()
            }
        }
    }

    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    ApplicationDetailScreen(
        uiState = uiState,
        onBack = onBack,
        modifier = modifier,
    )
}

/** Stateless read-only application detail screen (CR-01). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ApplicationDetailScreen(
    uiState: ApplicationDetailUiState,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
    onOpenExternalUrl: ((String) -> Boolean)? = null,
) {
    val snackbarHostState = remember { SnackbarHostState() }
    val coroutineScope = rememberCoroutineScope()
    val context = LocalContext.current
    val noBrowserMessage = stringResource(R.string.application_detail_no_browser)

    val launchExternalUrl: (String) -> Unit = { safeUrl ->
        val opened = onOpenExternalUrl?.invoke(safeUrl) ?: openSafeExternalUrl(context, safeUrl)
        if (!opened) {
            coroutineScope.launch {
                snackbarHostState.showSnackbar(noBrowserMessage)
            }
        }
    }

    Scaffold(
        modifier = modifier.fillMaxSize(),
        topBar = {
            TopAppBar(
                title = { Text(stringResource(R.string.application_detail_title)) },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(
                            painter = painterResource(R.drawable.ic_arrow_back),
                            contentDescription = stringResource(R.string.nav_back),
                        )
                    }
                },
            )
        },
        snackbarHost = { SnackbarHost(hostState = snackbarHostState) },
    ) { innerPadding ->
        when (uiState) {
            ApplicationDetailUiState.Loading -> Box(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(innerPadding),
                contentAlignment = Alignment.Center,
            ) {
                CircularProgressIndicator()
            }
            ApplicationDetailUiState.NotFound -> Column(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(innerPadding)
                    .padding(24.dp),
                verticalArrangement = Arrangement.Center,
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Text(
                    text = stringResource(R.string.application_not_found),
                    style = MaterialTheme.typography.titleMedium,
                    textAlign = TextAlign.Center,
                )
                Spacer(Modifier.height(16.dp))
                Button(onClick = onBack) {
                    Text(stringResource(R.string.application_back_to_applications))
                }
            }
            is ApplicationDetailUiState.Loaded -> ApplicationDetailContent(
                detail = uiState.detail,
                onOpenSafeUrl = launchExternalUrl,
                modifier = Modifier
                    .fillMaxSize()
                    .padding(innerPadding),
            )
        }
    }
}

@Composable
private fun ApplicationDetailContent(
    detail: ApplicationDetail,
    onOpenSafeUrl: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val application = detail.application
    val roleTitle = application.roleTitle.ifBlank {
        stringResource(R.string.application_untitled_role)
    }
    val employer = application.employer.ifBlank {
        stringResource(R.string.application_unknown_employer)
    }
    val roleType = application.roleType?.takeIf { it.isNotBlank() }

    Column(
        modifier = modifier
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        // Header
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(
                text = roleTitle,
                style = MaterialTheme.typography.headlineSmall,
            )
            Text(
                text = employer,
                style = MaterialTheme.typography.titleMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                ApplicationStatusBadge(status = application.status)
                if (roleType != null) {
                    Surface(
                        shape = RoundedCornerShape(8.dp),
                        color = MaterialTheme.colorScheme.secondaryContainer,
                        contentColor = MaterialTheme.colorScheme.onSecondaryContainer,
                    ) {
                        Text(
                            text = roleType,
                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
                            style = MaterialTheme.typography.labelMedium,
                        )
                    }
                }
            }
        }

        // Details card
        DetailsCard(
            application = application,
            onOpenSafeUrl = onOpenSafeUrl,
        )

        // Notes card
        val notes = application.notes?.takeIf { it.isNotBlank() }
        if (notes != null) {
            SectionCard(title = stringResource(R.string.application_detail_section_notes)) {
                SelectionContainer {
                    Text(
                        text = notes,
                        style = MaterialTheme.typography.bodyMedium,
                    )
                }
            }
        }

        // Contacts section
        SectionCard(title = stringResource(R.string.application_detail_section_contacts)) {
            if (detail.contacts.isEmpty()) {
                Text(
                    text = stringResource(R.string.application_detail_no_contacts),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            } else {
                detail.contacts.forEachIndexed { index, contactWithNumbers ->
                    if (index > 0) {
                        HorizontalDivider()
                    }
                    ContactItem(contactWithNumbers = contactWithNumbers)
                }
            }
        }

        // Linked documents section
        SectionCard(title = stringResource(R.string.application_detail_section_documents)) {
            if (detail.linkedDocuments.isEmpty()) {
                Text(
                    text = stringResource(R.string.application_detail_no_documents),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            } else {
                detail.linkedDocuments.forEachIndexed { index, document ->
                    if (index > 0) {
                        HorizontalDivider()
                    }
                    LinkedDocumentItem(document = document)
                }
            }
        }

        // Linked calls & meetings section
        SectionCard(title = stringResource(R.string.application_detail_section_meetings)) {
            if (detail.linkedMeetings.isEmpty()) {
                Text(
                    text = stringResource(R.string.application_detail_no_meetings),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            } else {
                detail.linkedMeetings.forEachIndexed { index, meeting ->
                    if (index > 0) {
                        HorizontalDivider()
                    }
                    LinkedMeetingItem(meeting = meeting)
                }
            }
        }
    }
}

@Composable
private fun DetailsCard(
    application: ApplicationEntity,
    onOpenSafeUrl: (String) -> Unit,
) {
    val appliedOn = application.appliedOn
    val closesOn = application.closesOn
    val nextStep = application.nextStep?.takeIf { it.isNotBlank() }
    val nextStepDue = application.nextStepDue
    val source = application.source
    val rawSourceUrl = application.sourceUrl?.takeIf { it.isNotBlank() }
    val resumeVersionLabel = application.resumeVersionLabel?.takeIf { it.isNotBlank() }

    val hasAnyDetail = appliedOn != null ||
        closesOn != null ||
        nextStep != null ||
        nextStepDue != null ||
        source != null ||
        rawSourceUrl != null ||
        resumeVersionLabel != null

    SectionCard(title = stringResource(R.string.application_detail_section_details)) {
        if (!hasAnyDetail) {
            Text(
                text = stringResource(R.string.application_detail_no_additional_details),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        } else {
            if (appliedOn != null) {
                DetailField(
                    label = stringResource(R.string.application_detail_applied_on),
                    value = formatApplicationDate(appliedOn),
                )
            }
            if (closesOn != null) {
                DetailField(
                    label = stringResource(R.string.application_detail_closes_on),
                    value = formatApplicationDate(closesOn),
                )
            }
            if (nextStep != null) {
                DetailField(
                    label = stringResource(R.string.application_detail_next_step),
                    value = nextStep,
                    selectable = true,
                )
            }
            if (nextStepDue != null) {
                DetailField(
                    label = stringResource(R.string.application_detail_next_step_due),
                    value = formatApplicationDate(nextStepDue),
                )
            }
            if (source != null) {
                DetailField(
                    label = stringResource(R.string.application_detail_source),
                    value = stringResource(source.labelRes()),
                )
            }
            if (rawSourceUrl != null) {
                SourceUrlField(
                    rawUrl = rawSourceUrl,
                    onOpenSafeUrl = onOpenSafeUrl,
                )
            }
            if (resumeVersionLabel != null) {
                DetailField(
                    label = stringResource(R.string.application_detail_resume_version),
                    value = resumeVersionLabel,
                    selectable = true,
                )
            }
        }
    }
}

@Composable
private fun SourceUrlField(
    rawUrl: String,
    onOpenSafeUrl: (String) -> Unit,
) {
    val safeUrl = parseSafeExternalUrl(rawUrl)
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(
            text = stringResource(R.string.application_detail_source_url),
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        if (safeUrl != null) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable(
                        role = Role.Button,
                        onClickLabel = stringResource(R.string.application_detail_open_external_link),
                        onClick = { onOpenSafeUrl(safeUrl) },
                    )
                    .padding(vertical = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    text = safeUrl,
                    modifier = Modifier.weight(1f),
                    style = MaterialTheme.typography.bodyMedium.copy(
                        textDecoration = TextDecoration.Underline,
                    ),
                    color = MaterialTheme.colorScheme.primary,
                )
                Icon(
                    painter = painterResource(R.drawable.ic_open_in_new),
                    contentDescription = null,
                    modifier = Modifier.size(18.dp),
                    tint = MaterialTheme.colorScheme.primary,
                )
            }
        } else {
            SelectionContainer {
                Text(
                    text = rawUrl,
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
        }
    }
}

@Composable
private fun ContactItem(contactWithNumbers: ContactWithPhoneNumbers) {
    val contact = contactWithNumbers.contact
    val contactName = contact.name.ifBlank {
        stringResource(R.string.contact_unnamed_fallback)
    }
    val role = contact.role?.takeIf { it.isNotBlank() }
    val organisation = contact.organisation?.takeIf { it.isNotBlank() }
    val email = contact.email?.takeIf { it.isNotBlank() }

    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(
            text = contactName,
            style = MaterialTheme.typography.titleSmall,
        )
        if (role != null) {
            DetailField(
                label = stringResource(R.string.application_detail_contact_role_label),
                value = role,
            )
        }
        if (organisation != null) {
            DetailField(
                label = stringResource(R.string.application_detail_contact_organisation_label),
                value = organisation,
            )
        }
        if (email != null) {
            DetailField(
                label = stringResource(R.string.application_detail_contact_email_label),
                value = email,
                selectable = true,
            )
        }
        contactWithNumbers.phoneNumbers.forEach { number ->
            if (number.e164.isNotBlank()) {
                Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    SelectionContainer {
                        Text(
                            text = number.e164,
                            style = MaterialTheme.typography.bodyMedium,
                        )
                    }
                    val label = number.label?.takeIf { it.isNotBlank() }
                    if (label != null) {
                        Text(
                            text = label,
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun LinkedDocumentItem(document: LinkedDocumentEntity) {
    val title = document.title.ifBlank {
        stringResource(R.string.document_untitled)
    }
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            text = title,
            modifier = Modifier
                .weight(1f)
                .padding(end = 12.dp),
            style = MaterialTheme.typography.bodyMedium,
        )
        Surface(
            shape = RoundedCornerShape(8.dp),
            color = MaterialTheme.colorScheme.surfaceVariant,
            contentColor = MaterialTheme.colorScheme.onSurfaceVariant,
        ) {
            Text(
                text = stringResource(document.kind.labelRes()),
                modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                style = MaterialTheme.typography.labelMedium,
            )
        }
    }
}

@Composable
private fun LinkedMeetingItem(meeting: LinkedMeetingEntity) {
    val title = meeting.title.ifBlank {
        stringResource(R.string.meeting_untitled)
    }
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            text = title,
            modifier = Modifier
                .weight(1f)
                .padding(end = 12.dp),
            style = MaterialTheme.typography.bodyMedium,
        )
        Text(
            text = formatApplicationDate(meeting.meetingDate),
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun SectionCard(
    title: String,
    content: @Composable () -> Unit,
) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surfaceContainer,
        ),
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text(
                text = title,
                style = MaterialTheme.typography.titleSmall,
                color = MaterialTheme.colorScheme.onSurface,
            )
            content()
        }
    }
}

@Composable
private fun DetailField(
    label: String,
    value: String,
    selectable: Boolean = false,
) {
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        if (selectable) {
            SelectionContainer {
                Text(
                    text = value,
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
        } else {
            Text(
                text = value,
                style = MaterialTheme.typography.bodyMedium,
            )
        }
    }
}

@Preview(showBackground = true)
@Composable
private fun ApplicationDetailScreenPreview() {
    CallReadyTheme {
        ApplicationDetailScreen(
            uiState = ApplicationDetailUiState.Loaded(
                ApplicationDetail(
                    application = ApplicationEntity(
                        id = "app-1",
                        roleTitle = "Graduate Data Analyst",
                        employer = "Example Health Pty Ltd",
                        roleType = "Graduate",
                        source = ApplicationSource.LINKEDIN,
                        sourceUrl = "https://jobs.example.com/listing/1234",
                        status = ApplicationStatus.INTERVIEW,
                        appliedOn = LocalDate.of(2026, 11, 20),
                        closesOn = LocalDate.of(2026, 12, 10),
                        nextStep = "Panel interview",
                        nextStepDue = LocalDate.of(2026, 12, 5),
                        resumeVersionLabel = "Graduate v3",
                        notes = "Synthetic note: focus on SQL and health analytics project.",
                        createdAt = Instant.parse("2026-11-20T01:00:00Z"),
                        updatedAt = Instant.parse("2026-11-22T01:00:00Z"),
                    ),
                    contacts = listOf(
                        ContactWithPhoneNumbers(
                            contact = ContactEntity(
                                id = "contact-1",
                                applicationId = "app-1",
                                name = "Pat Placeholder",
                                organisation = "Example Talent Partners",
                                role = "Recruiter",
                                email = "pat.placeholder@example.com",
                            ),
                            phoneNumbers = listOf(
                                PhoneNumberEntity(
                                    id = "num-1",
                                    contactId = "contact-1",
                                    e164 = "+61491570156",
                                    label = "mobile",
                                ),
                            ),
                        ),
                    ),
                    linkedDocuments = listOf(
                        LinkedDocumentEntity(
                            applicationId = "app-1",
                            documentId = "doc-1",
                            title = "Synthetic job ad",
                            kind = DocumentKind.JOB_AD,
                            position = 0,
                        ),
                    ),
                    linkedMeetings = listOf(
                        LinkedMeetingEntity(
                            applicationId = "app-1",
                            meetingId = "meet-1",
                            title = "Synthetic phone screen",
                            meetingDate = LocalDate.of(2026, 11, 25),
                            position = 0,
                        ),
                    ),
                ),
            ),
            onBack = {},
        )
    }
}
