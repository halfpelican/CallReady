package au.com.callready.ui.applications

import androidx.annotation.StringRes
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import au.com.callready.R
import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.DocumentKind
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle

@StringRes
fun ApplicationStatus.labelRes(): Int = when (this) {
    ApplicationStatus.DRAFT -> R.string.application_status_draft
    ApplicationStatus.APPLIED -> R.string.application_status_applied
    ApplicationStatus.CONTACTED -> R.string.application_status_contacted
    ApplicationStatus.INTERVIEW -> R.string.application_status_interview
    ApplicationStatus.OFFER -> R.string.application_status_offer
    ApplicationStatus.REJECTED -> R.string.application_status_rejected
    ApplicationStatus.WITHDRAWN -> R.string.application_status_withdrawn
    ApplicationStatus.CLOSED -> R.string.application_status_closed
}

@Composable
fun applicationStatusLabel(status: ApplicationStatus?): String =
    status?.let { stringResource(it.labelRes()) }
        ?: stringResource(R.string.application_unknown_status)

@StringRes
fun ApplicationSource.labelRes(): Int = when (this) {
    ApplicationSource.SEEK -> R.string.application_source_seek
    ApplicationSource.LINKEDIN -> R.string.application_source_linkedin
    ApplicationSource.DIRECT -> R.string.application_source_direct
    ApplicationSource.UNI -> R.string.application_source_uni
    ApplicationSource.OTHER -> R.string.application_source_other
}

@StringRes
fun DocumentKind.labelRes(): Int = when (this) {
    DocumentKind.JOB_AD -> R.string.document_kind_job_ad
    DocumentKind.RESUME -> R.string.document_kind_resume
    DocumentKind.COVER_LETTER -> R.string.document_kind_cover_letter
    DocumentKind.OTHER -> R.string.document_kind_other
}

fun formatApplicationDate(date: LocalDate): String =
    DateTimeFormatter.ofLocalizedDate(FormatStyle.MEDIUM).format(date)

fun formatApplicationTimestamp(instant: Instant): String =
    DateTimeFormatter.ofLocalizedDateTime(FormatStyle.MEDIUM)
        .withZone(ZoneId.systemDefault())
        .format(instant)

@Composable
fun ApplicationStatusBadge(
    status: ApplicationStatus?,
    modifier: Modifier = Modifier,
) {
    val containerColor = when {
        status?.isLive == true -> MaterialTheme.colorScheme.primaryContainer
        status == ApplicationStatus.OFFER -> MaterialTheme.colorScheme.tertiaryContainer
        else -> MaterialTheme.colorScheme.surfaceVariant
    }
    val contentColor = when {
        status?.isLive == true -> MaterialTheme.colorScheme.onPrimaryContainer
        status == ApplicationStatus.OFFER -> MaterialTheme.colorScheme.onTertiaryContainer
        else -> MaterialTheme.colorScheme.onSurfaceVariant
    }
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(8.dp),
        color = containerColor,
        contentColor = contentColor,
    ) {
        Text(
            text = applicationStatusLabel(status),
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp),
            style = MaterialTheme.typography.labelMedium,
        )
    }
}
