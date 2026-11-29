package au.com.callready.data.local.converter

import androidx.room3.ColumnTypeConverter
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.serializer
import kotlinx.serialization.json.Json

/**
 * Stores a `List<String>` (matchedSkills, missingSkills, questionsAsked) as a JSON array in a TEXT
 * column. An empty list is stored as `[]`, never as NULL. JSON escaping keeps commas, quotes and
 * newlines inside an item intact, which a delimiter-joined string would not.
 */
object StringListConverter {

    private val serializer = ListSerializer(String.serializer())

    @ColumnTypeConverter
    fun listToJson(value: List<String>): String = Json.encodeToString(serializer, value)

    @ColumnTypeConverter
    fun jsonToList(value: String): List<String> = Json.decodeFromString(serializer, value)
}
