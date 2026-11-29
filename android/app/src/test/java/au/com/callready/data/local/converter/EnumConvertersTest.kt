package au.com.callready.data.local.converter

import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.CallType
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

/**
 * The stored text is a contract with every database already on a phone: these tests pin it to the
 * spec's spelling so that renaming or reordering a Kotlin constant cannot silently change it.
 */
class EnumConvertersTest {

    @Test
    fun `status is stored with the spec spelling`() {
        assertEquals(
            listOf("Draft", "Applied", "Contacted", "Interview", "Offer", "Rejected", "Withdrawn", "Closed"),
            ApplicationStatus.entries.map(EnumConverters::statusToText),
        )
    }

    @Test
    fun `source is stored with the spec spelling`() {
        assertEquals(
            listOf("Seek", "LinkedIn", "direct", "uni"),
            ApplicationSource.entries.map(EnumConverters::sourceToText),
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
        CallType.entries.forEach {
            assertEquals(it, EnumConverters.textToCallType(EnumConverters.callTypeToText(it)))
        }
    }

    @Test
    fun `unknown stored text is rejected rather than mapped to a wrong value`() {
        assertThrows(IllegalArgumentException::class.java) { EnumConverters.textToStatus("APPLIED") }
        assertThrows(IllegalArgumentException::class.java) { EnumConverters.textToSource("seek") }
        assertThrows(IllegalArgumentException::class.java) { EnumConverters.textToCallType("") }
    }
}
