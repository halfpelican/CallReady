package au.com.callready.ui.applications

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.ContextWrapper
import android.content.Intent
import android.net.Uri
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.Shadows.shadowOf

@RunWith(AndroidJUnit4::class)
class SafeExternalUrlTest {

    @Test
    fun `parseSafeExternalUrl accepts valid http and https urls`() {
        val valid = listOf(
            "https://jobs.example.com/listing/1234" to "https://jobs.example.com/listing/1234",
            "http://careers.example.org/roles?id=42#details" to "http://careers.example.org/roles?id=42#details",
            "HTTPS://JOBS.EXAMPLE.COM:8443/path" to "HTTPS://JOBS.EXAMPLE.COM:8443/path",
            "  https://jobs.example.com/trimmed  " to "https://jobs.example.com/trimmed",
            "https://[::1]:8443/local-test" to "https://[::1]:8443/local-test",
        )

        valid.forEach { (raw, expected) ->
            assertEquals("Expected valid URL for $raw", expected, parseSafeExternalUrl(raw))
        }
    }

    @Test
    fun `parseSafeExternalUrl rejects dangerous schemes, credentials, control chars, whitespace and malformed uris`() {
        val rejected = listOf(
            null,
            "",
            "   ",
            "javascript:alert(1)",
            "JAVASCRIPT:alert(1)",
            "file:///etc/passwd",
            "content://au.com.callready/provider/1",
            "intent://jobs.example.com/#Intent;scheme=https;end",
            "tel:+61491570006",
            "mailto:recruiter@example.com",
            "ftp://files.example.com/ad.pdf",
            "ftps://files.example.com/ad.pdf",
            "https:jobs.example.com",
            "https://",
            "https:///path",
            "http://:8080/path",
            "https://user:pass@jobs.example.com/listing",
            "https://user@jobs.example.com/listing",
            "https://@jobs.example.com/listing",
            "https://jobs.example.com/with space",
            "https://jobs.example.com/with\u00A0nbsp",
            "https://jobs.example.com/with\\backslash",
            "https://jobs.example.com/\u0000nul",
            "\nhttps://jobs.example.com/leading-newline",
            "https://jobs.example.com/\r",
            "https://jobs.example.com/\t",
            "https://jobs.example.com/\u001F",
            "https://jobs.example.com/\u007F",
            "https://[unclosed-ipv6/path",
            "jobs.example.com/no-scheme",
        )

        rejected.forEach { raw ->
            assertNull("Expected null for $raw", parseSafeExternalUrl(raw))
        }
    }

    @Test
    fun `openSafeExternalUrl launches browsable ACTION_VIEW intent with normalized scheme`() {
        val activity = Robolectric.buildActivity(Activity::class.java).setup().get()

        val opened = openSafeExternalUrl(activity, "  HTTPS://jobs.example.com/listing/1234?ref=demo  ")

        assertTrue(opened)
        val started = shadowOf(activity).nextStartedActivity
        assertNotNull(started)
        assertEquals(Intent.ACTION_VIEW, started.action)
        assertTrue(started.hasCategory(Intent.CATEGORY_BROWSABLE))
        assertEquals(Uri.parse("https://jobs.example.com/listing/1234?ref=demo"), started.data)
    }

    @Test
    fun `openSafeExternalUrl rejects unsafe urls and returns false when browser is unavailable or forbidden`() {
        val activity = Robolectric.buildActivity(Activity::class.java).setup().get()

        assertFalse(openSafeExternalUrl(activity, "javascript:alert(1)"))
        assertNull(shadowOf(activity).nextStartedActivity)

        val noActivityContext = object : ContextWrapper(activity) {
            override fun startActivity(intent: Intent?) {
                throw ActivityNotFoundException("No browser")
            }
        }
        assertFalse(openSafeExternalUrl(noActivityContext, "https://jobs.example.com/listing/1"))

        val forbiddenContext = object : ContextWrapper(activity) {
            override fun startActivity(intent: Intent?) {
                throw SecurityException("Denied")
            }
        }
        assertFalse(openSafeExternalUrl(forbiddenContext, "https://jobs.example.com/listing/1"))
    }
}
