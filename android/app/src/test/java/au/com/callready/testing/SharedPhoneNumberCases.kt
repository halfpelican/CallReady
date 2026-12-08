package au.com.callready.testing

import java.io.File
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json

/**
 * The repo's `shared/phone-number-cases.json`: the one file of number cases the server's normaliser
 * and the phone's are both held to (C-12, "Phone numbers are compared as exact text"; created by
 * S2-1, read here from S4-1). The server's test is
 * `backend/apps/applications/tests/test_phone_number_cases.py`, which also documents the format.
 */
object SharedPhoneNumberCases {

    /** One case: a short unique label, what was typed (null for none), and the E.164 expected (null for refused). */
    @Serializable
    data class Case(val description: String, val input: String?, val expected: String?)

    /** Strict, as the demo files are read: a key this test does not know means the format changed. */
    private val json = Json {
        ignoreUnknownKeys = false
        explicitNulls = true
    }

    /**
     * The file. Gradle passes its path as `callready.phoneNumberCases`; when a test runs some other
     * way, it is found by walking up from the working directory.
     */
    fun file(): File {
        System.getProperty("callready.phoneNumberCases")?.let { return File(it) }
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            val candidate = File(dir, "shared/phone-number-cases.json")
            if (candidate.isFile) return candidate
            dir = dir.parentFile
        }
        error("shared/phone-number-cases.json not found: run the tests through Gradle, or from inside the repository")
    }

    /** Every case, in file order. Throws if the file is missing or not in the expected format. */
    fun load(): List<Case> {
        val file = file()
        check(file.isFile) { "$file is missing: the shared number cases have moved" }
        return json.decodeFromString(ListSerializer(Case.serializer()), file.readText(Charsets.US_ASCII))
    }
}
