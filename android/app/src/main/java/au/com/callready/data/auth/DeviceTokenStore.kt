package au.com.callready.data.auth

import android.content.Context
import android.util.Log
import au.com.callready.di.IoDispatcher
import dagger.hilt.android.qualifiers.ApplicationContext
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.StandardCopyOption
import java.security.GeneralSecurityException
import java.security.ProviderException
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.withContext
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json

/** Result of reading the stored device token from disk. */
sealed interface TokenReadResult {
    data object Absent : TokenReadResult
    data class Present(val session: StoredDeviceSession) : TokenReadResult
    data object Corrupted : TokenReadResult
}

/** Persistent encrypted storage for the current device token and metadata (C-02, C-24). */
interface DeviceTokenStore {
    suspend fun read(): TokenReadResult
    suspend fun write(session: StoredDeviceSession)
    suspend fun clear()
    suspend fun clearIfTokenMatches(expectedToken: String): Boolean

    /** Reads and decrypts from disk under [FileDeviceTokenStore]'s lock. Background thread only. */
    fun readBlocking(): TokenReadResult

    /** Encrypts and atomically persists [session] under lock. Background thread only. */
    fun writeBlocking(session: StoredDeviceSession)

    /** Deletes the stored token and clears the in-memory cache under lock. Background thread only. */
    fun clearBlocking()

    /**
     * Reads from the synchronized in-memory cache if initialized, or from disk if cold-started.
     * Call from a background thread only (such as OkHttp's request thread).
     */
    fun readIfUninitializedBlocking(): TokenReadResult

    /**
     * Deletes the stored token only if its token matches [expectedToken].
     * Call from a background thread only.
     */
    fun clearIfTokenMatchesBlocking(expectedToken: String): Boolean
}

/**
 * Stores the AES-256-GCM encrypted device session in `noBackupFilesDir/device_token.bin`
 * (C-24 rulings 1, 2, 10).
 *
 * Binary envelope: `[versionByte (1)] [ivLen (1)] [iv (ivLen)] [ciphertext + GCM tag]`.
 *
 * When `device_token.bin` does not exist, [read] returns [TokenReadResult.Absent] immediately
 * without touching [TokenCipher], so fresh installs never invoke `AndroidKeyStore`.
 */
@Singleton
class FileDeviceTokenStore internal constructor(
    private val tokenFile: File,
    private val tokenCipher: TokenCipher,
    private val json: Json,
    private val ioDispatcher: CoroutineDispatcher,
) : DeviceTokenStore {

    @Inject
    constructor(
        @ApplicationContext context: Context,
        tokenCipher: TokenCipher,
        json: Json,
        @IoDispatcher ioDispatcher: CoroutineDispatcher,
    ) : this(
        tokenFile = File(context.noBackupFilesDir, FILE_NAME),
        tokenCipher = tokenCipher,
        json = json,
        ioDispatcher = ioDispatcher,
    )

    private sealed interface CacheState {
        data object Uninitialized : CacheState
        data object Absent : CacheState
        data class Present(val session: StoredDeviceSession) : CacheState
    }

    private val lock = Any()
    private var cacheState: CacheState = CacheState.Uninitialized
    private val tempFile: File get() = File(tokenFile.parentFile, TEMP_FILE_NAME)

    override suspend fun read(): TokenReadResult = withContext(ioDispatcher) {
        readBlocking()
    }

    override suspend fun write(session: StoredDeviceSession) {
        withContext(ioDispatcher) {
            writeBlocking(session)
        }
    }

    override suspend fun clear() {
        withContext(ioDispatcher) {
            clearBlocking()
        }
    }

    override suspend fun clearIfTokenMatches(expectedToken: String): Boolean =
        withContext(ioDispatcher) {
            clearIfTokenMatchesBlocking(expectedToken)
        }

    override fun readBlocking(): TokenReadResult = synchronized(lock) {
        readLocked()
    }

    override fun writeBlocking(session: StoredDeviceSession) {
        synchronized(lock) {
            require(session.token.isNotBlank()) { "Device token must not be blank" }
            require(session.deviceId.isNotBlank()) { "Device id must not be blank" }
            require(session.deviceName.isNotBlank()) { "Device name must not be blank" }

            val plaintext = encodeSession(session)
            val encrypted = try {
                tokenCipher.encrypt(plaintext, ASSOCIATED_DATA)
            } finally {
                plaintext.fill(0)
            }
            val envelope = buildBinaryEnvelope(encrypted)

            val parent = tokenFile.parentFile
            if (parent != null && !parent.exists()) {
                parent.mkdirs()
            }

            try {
                FileOutputStream(tempFile).use { stream ->
                    stream.write(envelope)
                    stream.fd.sync()
                }
                moveReplacingTarget(tempFile.toPath(), tokenFile.toPath())
            } finally {
                if (tempFile.exists()) {
                    runCatching { tempFile.delete() }
                }
            }
            cacheState = CacheState.Present(session)
        }
    }

    override fun clearBlocking() {
        synchronized(lock) {
            clearLocked()
        }
    }

    override fun readIfUninitializedBlocking(): TokenReadResult =
        synchronized(lock) {
            when (val cached = cacheState) {
                is CacheState.Present -> TokenReadResult.Present(cached.session)
                CacheState.Absent -> TokenReadResult.Absent
                CacheState.Uninitialized -> readLocked()
            }
        }

    override fun clearIfTokenMatchesBlocking(expectedToken: String): Boolean =
        synchronized(lock) {
            val current = when (val cached = cacheState) {
                is CacheState.Present -> cached.session
                CacheState.Absent -> null
                CacheState.Uninitialized -> (readLocked() as? TokenReadResult.Present)?.session
            }
            if (current?.token == expectedToken) {
                clearLocked()
                true
            } else {
                false
            }
        }

    private fun readLocked(): TokenReadResult {
        if (!tokenFile.exists()) {
            cacheState = CacheState.Absent
            return TokenReadResult.Absent
        }
        return try {
            if (!tokenFile.isFile) {
                throw IOException("Token path is not a regular file")
            }
            val rawBytes = tokenFile.readBytes()
            val payload = parseBinaryEnvelope(rawBytes)
            val plaintext = tokenCipher.decrypt(payload, ASSOCIATED_DATA)
            val session = try {
                decodeSession(plaintext)
            } finally {
                plaintext.fill(0)
            }
            cacheState = CacheState.Present(session)
            TokenReadResult.Present(session)
        } catch (e: GeneralSecurityException) {
            handleReadFailure(e)
        } catch (e: ProviderException) {
            handleReadFailure(e)
        } catch (e: IOException) {
            handleReadFailure(e)
        } catch (e: SerializationException) {
            handleReadFailure(e)
        } catch (e: IllegalArgumentException) {
            handleReadFailure(e)
        }
    }

    private fun handleReadFailure(e: Exception): TokenReadResult {
        // Log only the exception class name (C-24 ruling 10), never message, stacktrace or token.
        safeLogWarning("Stored device token unreadable: ${e::class.java.simpleName}")
        clearLocked()
        return TokenReadResult.Corrupted
    }

    private fun clearLocked() {
        runCatching { tokenFile.delete() }
        runCatching { tempFile.delete() }
        cacheState = CacheState.Absent
    }

    private fun encodeSession(session: StoredDeviceSession): ByteArray {
        val serialized = json.encodeToString(
            StoredSessionEnvelope.serializer(),
            StoredSessionEnvelope(
                token = session.token,
                deviceId = session.deviceId,
                deviceName = session.deviceName,
            ),
        )
        return serialized.toByteArray(Charsets.UTF_8)
    }

    private fun decodeSession(plaintext: ByteArray): StoredDeviceSession {
        val decoder = Charsets.UTF_8.newDecoder()
            .onMalformedInput(CodingErrorAction.REPORT)
            .onUnmappableCharacter(CodingErrorAction.REPORT)
        val decoded = decoder.decode(ByteBuffer.wrap(plaintext)).toString()
        val envelope = json.decodeFromString(StoredSessionEnvelope.serializer(), decoded)
        if (envelope.token.isBlank() || envelope.deviceId.isBlank() || envelope.deviceName.isBlank()) {
            throw IllegalArgumentException("Stored session contains blank fields")
        }
        return StoredDeviceSession(
            token = envelope.token,
            deviceId = envelope.deviceId,
            deviceName = envelope.deviceName,
        )
    }

    private fun buildBinaryEnvelope(payload: EncryptedPayload): ByteArray {
        require(payload.iv.isNotEmpty() && payload.iv.size <= MAX_IV_BYTES) {
            "Invalid IV length: ${payload.iv.size}"
        }
        require(payload.ciphertext.isNotEmpty()) { "Ciphertext must not be empty" }
        val result = ByteArray(2 + payload.iv.size + payload.ciphertext.size)
        result[0] = FORMAT_VERSION
        result[1] = payload.iv.size.toByte()
        payload.iv.copyInto(result, destinationOffset = 2)
        payload.ciphertext.copyInto(result, destinationOffset = 2 + payload.iv.size)
        return result
    }

    private fun parseBinaryEnvelope(bytes: ByteArray): EncryptedPayload {
        if (bytes.size < MIN_ENVELOPE_BYTES) {
            throw IllegalArgumentException("Encrypted token payload is truncated")
        }
        if (bytes[0] != FORMAT_VERSION) {
            throw IllegalArgumentException("Unsupported encrypted token version")
        }
        val ivLen = bytes[1].toInt() and 0xFF
        if (ivLen == 0 || bytes.size <= 2 + ivLen) {
            throw IllegalArgumentException("Malformed IV length in token payload")
        }
        val iv = bytes.copyOfRange(2, 2 + ivLen)
        val ciphertext = bytes.copyOfRange(2 + ivLen, bytes.size)
        return EncryptedPayload(iv = iv, ciphertext = ciphertext)
    }

    private fun moveReplacingTarget(source: Path, target: Path) {
        try {
            Files.move(source, target, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE)
        } catch (_: AtomicMoveNotSupportedException) {
            Files.move(source, target, StandardCopyOption.REPLACE_EXISTING)
        }
    }

    private fun safeLogWarning(message: String) {
        try {
            Log.w(TAG, message)
        } catch (_: Throwable) {
            // Plain-JVM tests without Robolectric stub out android.util.Log.
        }
    }

    @Serializable
    private data class StoredSessionEnvelope(
        @SerialName("token")
        val token: String,
        @SerialName("device_id")
        val deviceId: String,
        @SerialName("device_name")
        val deviceName: String,
    ) {
        override fun toString(): String = "StoredSessionEnvelope(redacted)"
    }

    companion object {
        const val FILE_NAME = "device_token.bin"
        private const val TEMP_FILE_NAME = "device_token.bin.tmp"
        private const val TAG = "DeviceTokenStore"
        private const val FORMAT_VERSION: Byte = 1
        private const val MAX_IV_BYTES = 255
        private const val MIN_ENVELOPE_BYTES = 3
        val ASSOCIATED_DATA: ByteArray = "au.com.callready.device_token.v1:device_token.bin".toByteArray(Charsets.UTF_8)
    }
}
