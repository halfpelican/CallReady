package au.com.callready.data.local.converter

import androidx.room3.ColumnTypeConverter
import au.com.callready.data.local.entity.ApplicationSource
import au.com.callready.data.local.entity.ApplicationStatus
import au.com.callready.data.local.entity.CallType
import au.com.callready.data.local.entity.DocumentKind

/**
 * Enums are stored as their explicit `storedValue` text, not Room's built-in `name()` mapping.
 * The database turns Room's built-in enum converter off, so an enum without a converter here is a
 * compile error rather than a silent `name()` column.
 *
 * Reading never throws for the values the server sends (C-12, "Still open"): status, source and
 * document kind go through each enum's own `fromStoredValue`, which decides what an unknown value
 * reads as, so one row from a newer server cannot make a contact unreadable on the call path. The
 * call type stays strict: only this app writes it, into its own outbox.
 */
object EnumConverters {

    @ColumnTypeConverter
    fun statusToText(value: ApplicationStatus): String = value.storedValue

    /** See [ApplicationStatus.UNKNOWN_READS_AS]. */
    @ColumnTypeConverter
    fun textToStatus(value: String): ApplicationStatus? = ApplicationStatus.fromStoredValue(value)

    @ColumnTypeConverter
    fun sourceToText(value: ApplicationSource): String = value.storedValue

    /** See [ApplicationSource.UNKNOWN_READS_AS]. */
    @ColumnTypeConverter
    fun textToSource(value: String): ApplicationSource? = ApplicationSource.fromStoredValue(value)

    @ColumnTypeConverter
    fun documentKindToText(value: DocumentKind): String = value.storedValue

    @ColumnTypeConverter
    fun textToDocumentKind(value: String): DocumentKind = DocumentKind.fromStoredValue(value)

    @ColumnTypeConverter
    fun callTypeToText(value: CallType): String = value.storedValue

    /** Strict: an unknown call type means a bug in this app, never a value from the server. */
    @ColumnTypeConverter
    fun textToCallType(value: String): CallType = CallType.fromStoredValue(value)
}
