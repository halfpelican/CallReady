package au.com.callready.data.remote

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/**
 * Request body for `POST /api/auth/device-token`.
 *
 * [toString] is overridden so Retrofit's [retrofit2.Invocation] request tag never discloses the
 * account password or email if a request object is formatted for diagnostics (C-24 finding 5).
 */
@Serializable
data class DeviceSignInRequest(
    val email: String,
    val password: String,
    @SerialName("device_name")
    val deviceName: String,
) {
    override fun toString(): String = "DeviceSignInRequest(redacted)"
}

/**
 * Reply body for `201` from `POST /api/auth/device-token`.
 *
 * [toString] redacts [token] so it is never exposed through logs or exception strings.
 */
@Serializable
data class DeviceTokenResponse(
    val token: String,
    val device: DeviceInfoDto,
) {
    override fun toString(): String = "DeviceTokenResponse(token=[REDACTED], device=$device)"
}

/** Device summary returned inside [DeviceTokenResponse]. */
@Serializable
data class DeviceInfoDto(
    val id: String,
    val name: String,
    @SerialName("created_at")
    val createdAt: String,
)
