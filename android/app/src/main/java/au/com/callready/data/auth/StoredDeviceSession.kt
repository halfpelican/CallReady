package au.com.callready.data.auth

/**
 * Stored device session persisted in encrypted local storage (C-02).
 *
 * [toString] redacts [token] so logging or crash diagnostics never expose the credential.
 */
data class StoredDeviceSession(
    val token: String,
    val deviceId: String,
    val deviceName: String,
) {
    override fun toString(): String =
        "StoredDeviceSession(token=[REDACTED], deviceId=$deviceId, deviceName=$deviceName)"
}
