package au.com.callready.ui.applications

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.ContextWrapper
import android.content.Intent
import androidx.core.net.toUri
import java.net.URI
import java.net.URISyntaxException
import java.util.Locale

private val ALLOWED_SCHEMES = setOf("http", "https")

/**
 * Validates [raw] as a safe external HTTP or HTTPS URL (C-13 S7-1), returning the trimmed string
 * or `null` when missing, malformed, carrying credentials (`userinfo`), backslashes, whitespace,
 * control characters, or any non-HTTP(S) scheme.
 */
fun parseSafeExternalUrl(raw: String?): String? {
    if (raw == null) return null
    if (raw.any { it.code < 0x20 || it.code == 0x7F }) return null
    val trimmed = raw.trim()
    if (trimmed.isEmpty()) return null
    if (trimmed.any { it.isWhitespace() || it == '\\' }) return null
    if (!trimmed.startsWith("http://", ignoreCase = true) &&
        !trimmed.startsWith("https://", ignoreCase = true)
    ) {
        return null
    }

    val uri = try {
        URI(trimmed)
    } catch (_: URISyntaxException) {
        return null
    } catch (_: IllegalArgumentException) {
        return null
    }

    val scheme = uri.scheme?.lowercase(Locale.ROOT)
    if (!uri.isAbsolute || uri.isOpaque) return null
    if (scheme !in ALLOWED_SCHEMES) return null
    if (uri.host.isNullOrBlank()) return null
    if (uri.rawUserInfo != null) return null

    return trimmed
}

/**
 * Launches a browser/browsable viewer for [safeUrl] after re-validating both via [parseSafeExternalUrl]
 * and [toUri]. Returns `true` when [Context.startActivity] succeeds, `false` otherwise.
 */
fun openSafeExternalUrl(context: Context, safeUrl: String): Boolean {
    val validated = parseSafeExternalUrl(safeUrl) ?: return false
    val parsedJavaUri = try {
        URI(validated)
    } catch (_: URISyntaxException) {
        return false
    } catch (_: IllegalArgumentException) {
        return false
    }
    val uri = validated.toUri().normalizeScheme()
    val scheme = uri.scheme?.lowercase(Locale.ROOT)
    if (scheme !in ALLOWED_SCHEMES) return false
    if (uri.host.isNullOrBlank()) return false
    if (!uri.host.equals(parsedJavaUri.host, ignoreCase = true)) return false
    if (uri.userInfo != null || uri.encodedUserInfo != null) return false

    val intent = Intent(Intent.ACTION_VIEW, uri).apply {
        addCategory(Intent.CATEGORY_BROWSABLE)
        if (context.findActivity() == null) {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
    }
    return try {
        context.startActivity(intent)
        true
    } catch (_: ActivityNotFoundException) {
        false
    } catch (_: SecurityException) {
        false
    }
}

internal tailrec fun Context.findActivity(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.findActivity()
    else -> null
}
