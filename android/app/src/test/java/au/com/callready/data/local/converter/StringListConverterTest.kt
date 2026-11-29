package au.com.callready.data.local.converter

import org.junit.Assert.assertEquals
import org.junit.Test

class StringListConverterTest {

    @Test
    fun `an empty list is stored as an empty JSON array and read back empty`() {
        val stored = StringListConverter.listToJson(emptyList())

        assertEquals("[]", stored)
        assertEquals(emptyList<String>(), StringListConverter.jsonToList(stored))
    }

    @Test
    fun `items with commas, quotes, newlines and non-ASCII text survive a round trip in order`() {
        val questions = listOf(
            "Tell me about yourself",
            "Why this role, and why now?",
            "Describe a time you said \"no\" to a stakeholder",
            "Line one\nLine two",
            "Résumé gaps: café shifts in 2025",
            "",
        )

        val readBack = StringListConverter.jsonToList(StringListConverter.listToJson(questions))

        assertEquals(questions, readBack)
    }

    @Test
    fun `the stored form is a JSON array of strings`() {
        assertEquals("""["SQL","Python"]""", StringListConverter.listToJson(listOf("SQL", "Python")))
    }
}
