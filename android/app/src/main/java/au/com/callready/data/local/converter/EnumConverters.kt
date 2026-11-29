package au.com.callready.data.local.converter

import androidx.room3.ColumnTypeConverter
import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.CallType

/**
 * Enums are stored as their explicit `storedValue` text, not Room's built-in `name()` mapping.
 * The database turns Room's built-in enum converter off, so an enum without a converter here is a
 * compile error rather than a silent `name()` column.
 */
object EnumConverters {

    @ColumnTypeConverter
    fun statusToText(value: ApplicationStatus): String = value.storedValue

    @ColumnTypeConverter
    fun textToStatus(value: String): ApplicationStatus = ApplicationStatus.fromStoredValue(value)

    @ColumnTypeConverter
    fun sourceToText(value: ApplicationSource): String = value.storedValue

    @ColumnTypeConverter
    fun textToSource(value: String): ApplicationSource = ApplicationSource.fromStoredValue(value)

    @ColumnTypeConverter
    fun callTypeToText(value: CallType): String = value.storedValue

    @ColumnTypeConverter
    fun textToCallType(value: String): CallType = CallType.fromStoredValue(value)
}
