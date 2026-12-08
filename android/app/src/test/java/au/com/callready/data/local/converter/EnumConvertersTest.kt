package au.com.callready.data.local.converter

import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.CallType
import au.com.callready.data.local.entity.DocumentKind
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test

/**
 * The stored text is a contract with the server and with every database already on a phone: these
 * tests pin it to the server's spelling so that renaming or reordering a Kotlin constant cannot
 * silently change it. They also pin what an unknown value reads as (C-12, "Still open").
 */
class EnumConvertersTest {

    @Test
    fun `status is stored with the server's spelling`() {
        assertEquals(
            listOf("Draft", "Applied", "Contacted", "Interview", "Offer", "Rejected", "Withdrawn", "Closed"),
            ApplicationStatus.entries.map(EnumConverters::statusToText),
        )
    }

    @Test
    fun `source is stored with the server's spelling, other included`() {
        assertEquals(
            listOf("Seek", "LinkedIn", "direct", "uni", "other"),
            ApplicationSource.entries.map(EnumConverters::sourceToText),
        )
    }

    @Test
    fun `document kind is stored with the server's spelling`() {
        assertEquals(
            listOf("job_ad", "resume", "cover_letter", "other"),
            DocumentKind.entries.map(EnumConverters::documentKindToText),
        )
    }

    @Test
    fun `call type is stored with the spec spelling`() {
        assertEquals(
            listOf("admin", "screen", "interview", "other"),
            CallType.entries.map(EnumConverters::callTypeToText),
        )
    }

    @Test
    fun `every enum value survives a round trip`() {
        ApplicationStatus.entries.forEach {
            assertEquals(it, EnumConverters.textToStatus(EnumConverters.statusToText(it)))
        }
        ApplicationSource.entries.forEach {
            assertEquals(it, EnumConverters.textToSource(EnumConverters.sourceToText(it)))
        }
        DocumentKind.entries.forEach {
            assertEquals(it, EnumConverters.textToDocumentKind(EnumConverters.documentKindToText(it)))
        }
        CallType.entries.forEach {
            assertEquals(it, EnumConverters.textToCallType(EnumConverters.callTypeToText(it)))
        }
    }

    @Test
    fun `an unknown status reads as UNKNOWN_READS_AS, which names no status, and never throws`() {
        assertNull(ApplicationStatus.UNKNOWN_READS_AS)
        for (text in listOf("Shortlisted", "APPLIED", "applied", "", " Applied")) {
            assertEquals("<$text>", ApplicationStatus.UNKNOWN_READS_AS, EnumConverters.textToStatus(text))
        }
        assertEquals(ApplicationStatus.UNKNOWN_READS_AS, ApplicationStatus.fromStoredValue(null))
    }

    @Test
    fun `an unknown source reads as UNKNOWN_READS_AS, which is other, and a blank one as not recorded`() {
        assertEquals(ApplicationSource.OTHER, ApplicationSource.UNKNOWN_READS_AS)
        for (text in listOf("Jobs board", "seek", "Other", "OTHER")) {
            assertEquals("<$text>", ApplicationSource.UNKNOWN_READS_AS, EnumConverters.textToSource(text))
        }
        assertNull(EnumConverters.textToSource(""))
        assertNull(ApplicationSource.fromStoredValue(null))
    }

    @Test
    fun `a null, empty or unknown document kind reads as other, as Benjamin ruled`() {
        for (text in listOf("portfolio", "", "Job_Ad", "cover letter")) {
            assertEquals("<$text>", DocumentKind.OTHER, EnumConverters.textToDocumentKind(text))
        }
        assertEquals(DocumentKind.OTHER, DocumentKind.fromStoredValue(null))
    }

    @Test
    fun `an unknown call type is still rejected, because only this app writes it, into its own outbox`() {
        assertThrows(IllegalArgumentException::class.java) { EnumConverters.textToCallType("") }
        assertThrows(IllegalArgumentException::class.java) { EnumConverters.textToCallType("Admin") }
    }
}
