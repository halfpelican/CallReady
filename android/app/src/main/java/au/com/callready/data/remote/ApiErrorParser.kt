package au.com.callready.data.remote

import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.intOrNull
import okhttp3.Headers

/** Parsed DRF 400 validation errors from `POST /api/auth/device-token`. */
data class ParsedValidationError(
    val emailErrors: List<String> = emptyList(),
    val passwordErrors: List<String> = emptyList(),
    val deviceNameErrors: List<String> = emptyList(),
    val generalError: String? = null,
)

/** Parsed machine-readable `code` and optional `retry_after` from 403/409/429 JSON error bodies. */
data class CodedApiError(
    val code: String? = null,
    val retryAfterSeconds: Int? = null,
)

/** Parsed rate-limit details from a `429` response's `Retry-After` header and JSON `code`. */
data class RateLimitError(
    val retryAfterSeconds: Long? = null,
    val code: String? = null,
)

/**
 * Decodes error payloads per `backend/docs/api-contract.md`.
 *
 * Error kinds are identified strictly by HTTP status code and the `code` field, never by matching
 * English `detail` sentences.
 */
@Singleton
class ApiErrorParser @Inject constructor(
    private val json: Json,
) {

    fun parseValidationError(rawBody: String?): ParsedValidationError {
        val obj = parseObjectOrNull(rawBody) ?: return ParsedValidationError()
        val emailErrors = extractStringMessages(obj["email"])
        val passwordErrors = extractStringMessages(obj["password"])
        val deviceNameErrors = extractStringMessages(obj["device_name"])
        val nonFieldErrors = extractStringMessages(obj["non_field_errors"])
        val detailErrors = extractStringMessages(obj["detail"])
        return ParsedValidationError(
            emailErrors = emailErrors,
            passwordErrors = passwordErrors,
            deviceNameErrors = deviceNameErrors,
            generalError = (nonFieldErrors + detailErrors).firstOrNull(),
        )
    }

    fun parseCodedError(rawBody: String?): CodedApiError {
        val obj = parseObjectOrNull(rawBody) ?: return CodedApiError()
        val code = (obj["code"] as? JsonPrimitive)?.takeIf { it.isString }?.content?.takeIf { it.isNotBlank() }
        val retryAfterPrimitive = obj["retry_after"] as? JsonPrimitive
        val retryAfter = (retryAfterPrimitive?.intOrNull ?: retryAfterPrimitive?.content?.toIntOrNull())
            ?.takeIf { it > 0 }
        return CodedApiError(code = code, retryAfterSeconds = retryAfter)
    }

    fun parseRateLimit(headers: Headers, rawBody: String?): RateLimitError {
        val headerSeconds = headers["Retry-After"]?.trim()?.toLongOrNull()?.takeIf { it >= 0 }
        val coded = parseCodedError(rawBody)
        return RateLimitError(
            retryAfterSeconds = headerSeconds,
            code = coded.code,
        )
    }

    private fun parseObjectOrNull(rawBody: String?): JsonObject? {
        if (rawBody.isNullOrBlank()) return null
        return try {
            json.parseToJsonElement(rawBody) as? JsonObject
        } catch (_: SerializationException) {
            null
        } catch (_: IllegalArgumentException) {
            null
        }
    }

    private fun extractStringMessages(element: JsonElement?): List<String> = when (element) {
        is JsonArray -> element.mapNotNull { item ->
            (item as? JsonPrimitive)?.takeIf { it.isString }?.content?.trim()?.takeIf { it.isNotEmpty() }
        }
        is JsonPrimitive -> listOfNotNull(
            element.takeIf { it.isString }?.content?.trim()?.takeIf { it.isNotEmpty() },
        )
        else -> emptyList()
    }

    companion object {
        const val CODE_ACCOUNT_LOCKED = "account_locked"
        const val CODE_TOO_MANY_DEVICES = "too_many_devices"
        const val CODE_SYNC_IN_FLIGHT = "sync_in_flight"
        const val CODE_SYNC_BUSY = "sync_busy"
        const val DEFAULT_SYNC_RETRY_AFTER_SECONDS = 60L
    }
}
