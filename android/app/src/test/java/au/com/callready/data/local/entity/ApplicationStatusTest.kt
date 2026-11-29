package au.com.callready.data.local.entity

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Live" is defined twice, side by side, because Room queries need a compile-time constant:
 * [ApplicationStatus.isLive] for Kotlin and [ApplicationStatus.LIVE_SQL_LIST] for SQL. These tests
 * fail if either changes without the other, or if either drifts from SPEC F1.
 */
class ApplicationStatusTest {

    @Test
    fun `live is exactly Applied, Contacted and Interview as SPEC F1 says`() {
        val live = ApplicationStatus.entries.filter { it.isLive }.toSet()

        assertEquals(
            setOf(ApplicationStatus.APPLIED, ApplicationStatus.CONTACTED, ApplicationStatus.INTERVIEW),
            live,
        )
    }

    @Test
    fun `the SQL live list names exactly the stored values of the live statuses`() {
        val sqlList = ApplicationStatus.LIVE_SQL_LIST.trim()
        assertTrue("must be a parenthesised SQL list: $sqlList", sqlList.startsWith("(") && sqlList.endsWith(")"))

        val valuesInSql = Regex("'([^']*)'").findAll(sqlList).map { it.groupValues[1] }.toList()
        val liveStoredValues = ApplicationStatus.entries.filter { it.isLive }.map { it.storedValue }

        assertEquals("no duplicates in the SQL list", valuesInSql.size, valuesInSql.toSet().size)
        assertEquals(liveStoredValues.toSet(), valuesInSql.toSet())
    }

    @Test
    fun `the SQL live list contains nothing but quoted values, commas and spaces`() {
        // Guards against something like "('Applied') OR 1=1" sneaking into every live query.
        val inner = ApplicationStatus.LIVE_SQL_LIST.trim().removePrefix("(").removeSuffix(")")
        val leftover = inner.replace(Regex("'[^']*'"), "").replace(",", "").trim()

        assertEquals("", leftover)
    }
}
