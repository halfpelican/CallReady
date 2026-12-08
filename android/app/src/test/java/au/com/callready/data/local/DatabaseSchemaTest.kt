package au.com.callready.data.local

import androidx.room3.useReaderConnection
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.testing.DemoDataTesting
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.textColumn
import java.io.File
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

/** Schema version 2 (S4-1; C-12) as SQLite holds it, and as the committed schema file records it. */
@RunWith(AndroidJUnit4::class)
class DatabaseSchemaTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    /** One row of `PRAGMA foreign_key_list`: the parent table, child column, and ON DELETE action. */
    private data class ForeignKey(val parent: String, val from: String, val onDelete: String)

    private suspend fun foreignKeys(table: String): Set<ForeignKey> = db.database.useReaderConnection { connection ->
        connection.usePrepared("PRAGMA foreign_key_list(`$table`)") { statement ->
            val parent = statement.getColumnNames().indexOf("table")
            val from = statement.getColumnNames().indexOf("from")
            val onDelete = statement.getColumnNames().indexOf("on_delete")
            buildSet { while (statement.step()) add(ForeignKey(statement.getText(parent), statement.getText(from), statement.getText(onDelete))) }
        }
    }

    /** Column name to declared type, from `PRAGMA table_info`. */
    private suspend fun columnTypes(table: String): Map<String, String> = db.database.useReaderConnection { connection ->
        connection.usePrepared("PRAGMA table_info(`$table`)") { statement ->
            val name = statement.getColumnNames().indexOf("name")
            val type = statement.getColumnNames().indexOf("type")
            buildMap { while (statement.step()) put(statement.getText(name), statement.getText(type)) }
        }
    }

    @Test
    fun `the tables are the cache, the outbox and the sync state, and Snapshot and MatchScore are gone`() = runTest {
        val tables = db.database.textColumn(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT IN ('android_metadata', 'room_master_table', 'sqlite_sequence')",
        ).toSet()

        assertEquals(DemoDataTesting.TABLES.toSet(), tables)
        assertTrue("snapshot" !in tables && "match_score" !in tables)
    }

    @Test
    fun `cached rows are keyed by the server's id as text`() = runTest {
        for (table in listOf("application", "contact", "phone_number")) {
            assertEquals(table, "TEXT", columnTypes(table)["id"])
        }
        assertEquals("TEXT", columnTypes("prep_card")["applicationId"])
        assertEquals("TEXT", columnTypes("call_log")["id"])
        assertEquals("TEXT", columnTypes("call_log")["applicationId"])
    }

    @Test
    fun `every cached child cascades from its parent`() = runTest {
        assertEquals(setOf(ForeignKey("application", "applicationId", "CASCADE")), foreignKeys("contact"))
        assertEquals(setOf(ForeignKey("contact", "contactId", "CASCADE")), foreignKeys("phone_number"))
        assertEquals(setOf(ForeignKey("application", "applicationId", "CASCADE")), foreignKeys("prep_card"))
        assertEquals(setOf(ForeignKey("application", "applicationId", "CASCADE")), foreignKeys("linked_document"))
        assertEquals(setOf(ForeignKey("application", "applicationId", "CASCADE")), foreignKeys("linked_meeting"))
    }

    @Test
    fun `the outbox and the sync state have no foreign key`() = runTest {
        assertEquals(emptySet<ForeignKey>(), foreignKeys("call_log"))
        assertEquals(emptySet<ForeignKey>(), foreignKeys("sync_state"))
    }

    @Test
    fun `the committed schema file for version 2 is the schema this build creates`() = runTest {
        val identityHash = db.database.textColumn("SELECT identity_hash FROM room_master_table").single()
        val exported = Json.parseToJsonElement(schemaFile(2).readText()).jsonObject

        assertEquals(1, exported.getValue("formatVersion").jsonPrimitive.int)
        val database = exported.getValue("database").jsonObject
        assertEquals(2, database.getValue("version").jsonPrimitive.int)
        assertEquals(identityHash, database.getValue("identityHash").jsonPrimitive.content)
    }

    /** `android/app/schemas/<database class>/<version>.json`, found from the working directory. */
    private fun schemaFile(version: Int): File {
        val relative = "schemas/${CallReadyDatabase::class.java.name}/$version.json"
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            listOf(File(dir, relative), File(dir, "app/$relative"), File(dir, "android/app/$relative"))
                .firstOrNull { it.isFile }?.let { return it }
            dir = dir.parentFile
        }
        error("$relative not found: build the app so Room exports it, and run the tests through Gradle")
    }
}
