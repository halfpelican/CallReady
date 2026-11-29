package au.com.callready.data.local.converter

import java.time.Instant
import java.time.LocalDate
import org.junit.Assert.assertEquals
import org.junit.Test

class TimeConvertersTest {

    @Test
    fun `a LocalDate is stored as zero-padded ISO text and read back unchanged`() {
        val date = LocalDate.of(2026, 1, 5)

        val stored = TimeConverters.localDateToIsoText(date)

        assertEquals("2026-01-05", stored)
        assertEquals(date, TimeConverters.isoTextToLocalDate(stored))
    }

    @Test
    fun `a leap day survives a round trip`() {
        val leapDay = LocalDate.of(2028, 2, 29)

        assertEquals(leapDay, TimeConverters.isoTextToLocalDate(TimeConverters.localDateToIsoText(leapDay)))
    }

    @Test
    fun `stored date text sorts in date order`() {
        // Chosen so that any non-padded or day-first format would sort them wrongly.
        val dates = listOf(
            LocalDate.of(2026, 10, 1),
            LocalDate.of(2026, 9, 30),
            LocalDate.of(2027, 1, 5),
            LocalDate.of(2026, 12, 31),
            LocalDate.of(2026, 2, 3),
        )

        val sortedByStoredText = dates.sortedBy(TimeConverters::localDateToIsoText)

        assertEquals(dates.sorted(), sortedByStoredText)
    }

    @Test
    fun `an Instant is stored as epoch milliseconds and read back unchanged`() {
        val instant = Instant.parse("2026-11-10T23:15:30.123Z")

        val stored = TimeConverters.instantToEpochMilli(instant)

        assertEquals(instant.toEpochMilli(), stored)
        assertEquals(instant, TimeConverters.epochMilliToInstant(stored))
    }

    @Test
    fun `sub-millisecond precision is dropped on write`() {
        val instant = Instant.parse("2026-11-10T23:15:30.123456789Z")

        val readBack = TimeConverters.epochMilliToInstant(TimeConverters.instantToEpochMilli(instant))

        assertEquals(Instant.parse("2026-11-10T23:15:30.123Z"), readBack)
    }

    @Test
    fun `stored instants sort in time order`() {
        val instants = listOf(
            Instant.parse("2026-11-10T23:15:30Z"),
            Instant.parse("2026-11-10T23:15:29.999Z"),
            Instant.parse("1999-12-31T23:59:59Z"),
            Instant.parse("2026-11-11T00:00:00Z"),
        )

        assertEquals(instants.sorted(), instants.sortedBy(TimeConverters::instantToEpochMilli))
    }
}
