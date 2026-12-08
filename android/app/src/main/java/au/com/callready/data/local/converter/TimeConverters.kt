package au.com.callready.data.local.converter

import androidx.room3.ColumnTypeConverter
import java.time.Instant
import java.time.LocalDate
import java.time.format.DateTimeFormatter

/**
 * How `java.time` values are stored. Both forms sort correctly with SQL `ORDER BY`.
 *
 * - [LocalDate] (a calendar date with no time zone: appliedOn, closesOn, nextStepDue, meetingDate)
 *   is stored as ISO-8601 text, `yyyy-MM-dd`. Fixed-width, so text order is date order. SQLite's
 *   own date functions read this form, and it is readable in the Database Inspector.
 * - [Instant] (a moment in time: createdAt, updatedAt, generatedAt, startedAt, lastAttemptAt,
 *   lastSucceededAt) is stored as epoch milliseconds in an INTEGER column. Sub-millisecond
 *   precision is dropped on write, so a server time with microseconds reads back truncated.
 *
 * Room calls these only for non-null values; a null property is stored as SQL NULL.
 */
object TimeConverters {

    @ColumnTypeConverter
    fun localDateToIsoText(value: LocalDate): String = DateTimeFormatter.ISO_LOCAL_DATE.format(value)

    @ColumnTypeConverter
    fun isoTextToLocalDate(value: String): LocalDate = LocalDate.parse(value, DateTimeFormatter.ISO_LOCAL_DATE)

    @ColumnTypeConverter
    fun instantToEpochMilli(value: Instant): Long = value.toEpochMilli()

    @ColumnTypeConverter
    fun epochMilliToInstant(value: Long): Instant = Instant.ofEpochMilli(value)
}
