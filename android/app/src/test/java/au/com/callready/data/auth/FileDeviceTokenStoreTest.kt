package au.com.callready.data.auth

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import java.io.File
import java.security.ProviderException
import java.security.SecureRandom
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.runTest
import kotlinx.serialization.json.Json
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Tests [FileDeviceTokenStore] with a real software AES-256-GCM [TokenCipher] under Robolectric
 * (which provides a real `noBackupFilesDir`, since Robolectric does not provide `AndroidKeyStore`).
 */
@RunWith(AndroidJUnit4::class)
class FileDeviceTokenStoreTest {

    private val context: Context = ApplicationProvider.getApplicationContext()
    private val tokenFile = File(context.noBackupFilesDir, FileDeviceTokenStore.FILE_NAME)
    private val json = Json { ignoreUnknownKeys = true }

    /** Software AES-256-GCM cipher matching Android Keystore's cipher parameters and AAD binding. */
    private class SoftwareAesGcmTokenCipher(
        var secretKey: SecretKey = generateAes256Key(),
    ) : TokenCipher {
        var encryptCalls = 0
            private set
        var decryptCalls = 0
            private set
        private val random = SecureRandom()

        override fun encrypt(plaintext: ByteArray, associatedData: ByteArray): EncryptedPayload {
            encryptCalls++
            val iv = ByteArray(12).also { random.nextBytes(it) }
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.ENCRYPT_MODE, secretKey, GCMParameterSpec(128, iv))
            cipher.updateAAD(associatedData)
            val ciphertext = cipher.doFinal(plaintext)
            return EncryptedPayload(iv = iv, ciphertext = ciphertext)
        }

        override fun decrypt(payload: EncryptedPayload, associatedData: ByteArray): ByteArray {
            decryptCalls++
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, secretKey, GCMParameterSpec(128, payload.iv))
            cipher.updateAAD(associatedData)
            return cipher.doFinal(payload.ciphertext)
        }

        companion object {
            fun generateAes256Key(): SecretKey =
                KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()
        }
    }

    @After
    fun cleanUp() {
        tokenFile.delete()
        File(context.noBackupFilesDir, "device_token.bin.tmp").delete()
    }

    @Test
    fun `StoredDeviceSession toString redacts raw token`() {
        val session = StoredDeviceSession(
            token = "synthetic-secret-token-value-12345",
            deviceId = "device-id-1",
            deviceName = "Pixel 8",
        )
        val formatted = session.toString()
        assertFalse(formatted.contains("synthetic-secret-token-value-12345"))
        assertTrue(formatted.contains("[REDACTED]"))
        assertTrue(formatted.contains("device-id-1"))
    }

    @Test
    fun `absent file returns Absent without invoking TokenCipher`() = runTest {
        val cipher = SoftwareAesGcmTokenCipher()
        val store = FileDeviceTokenStore(context, cipher, json, StandardTestDispatcher(testScheduler))

        val result = store.read()

        assertEquals(TokenReadResult.Absent, result)
        assertEquals(0, cipher.encryptCalls)
        assertEquals(0, cipher.decryptCalls)
    }

    @Test
    fun `write and read round-trip in noBackupFilesDir with no plaintext bytes on disk`() = runTest {
        val cipher = SoftwareAesGcmTokenCipher()
        val store = FileDeviceTokenStore(context, cipher, json, StandardTestDispatcher(testScheduler))
        val session = StoredDeviceSession(
            token = "synthetic-bearer-token-abcdef012345",
            deviceId = "11111111-1111-4111-8111-111111111111",
            deviceName = "Test Phone",
        )

        store.write(session)

        assertTrue(tokenFile.exists())
        assertEquals(context.noBackupFilesDir, tokenFile.parentFile)
        val rawText = tokenFile.readBytes().toString(Charsets.ISO_8859_1)
        assertFalse(rawText.contains(session.token))
        assertFalse(rawText.contains(session.deviceId))
        assertFalse(rawText.contains(session.deviceName))

        assertEquals(TokenReadResult.Present(session), store.read())
    }

    @Test
    fun `every write generates a fresh IV and new ciphertext bytes`() = runTest {
        val cipher = SoftwareAesGcmTokenCipher()
        val store = FileDeviceTokenStore(context, cipher, json, StandardTestDispatcher(testScheduler))
        val session = StoredDeviceSession(
            token = "synthetic-bearer-token-repeat",
            deviceId = "22222222-2222-4222-8222-222222222222",
            deviceName = "Pixel 8",
        )

        store.write(session)
        val firstBytes = tokenFile.readBytes()

        store.write(session)
        val secondBytes = tokenFile.readBytes()

        assertFalse(firstBytes.contentEquals(secondBytes))
        assertEquals(TokenReadResult.Present(session), store.read())
    }

    @Test
    fun `tampered ciphertext returns Corrupted and deletes the file`() = runTest {
        val cipher = SoftwareAesGcmTokenCipher()
        val store = FileDeviceTokenStore(context, cipher, json, StandardTestDispatcher(testScheduler))
        store.write(
            StoredDeviceSession(
                token = "synthetic-bearer-token-tamper",
                deviceId = "33333333-3333-4333-8333-333333333333",
                deviceName = "Pixel 8",
            ),
        )

        val bytes = tokenFile.readBytes()
        bytes[bytes.lastIndex] = (bytes.last().toInt() xor 0xFF).toByte()
        tokenFile.writeBytes(bytes)

        assertEquals(TokenReadResult.Corrupted, store.read())
        assertFalse(tokenFile.exists())
        assertEquals(TokenReadResult.Absent, store.readIfUninitializedBlocking())
    }

    @Test
    fun `wrong decryption key returns Corrupted and deletes the file`() = runTest {
        val cipher = SoftwareAesGcmTokenCipher()
        val store = FileDeviceTokenStore(context, cipher, json, StandardTestDispatcher(testScheduler))
        store.write(
            StoredDeviceSession(
                token = "synthetic-bearer-token-keyloss",
                deviceId = "44444444-4444-4444-8444-444444444444",
                deviceName = "Pixel 8",
            ),
        )

        // Simulate key loss or replacement after backup restore without Keystore key.
        cipher.secretKey = SoftwareAesGcmTokenCipher.generateAes256Key()

        assertEquals(TokenReadResult.Corrupted, store.read())
        assertFalse(tokenFile.exists())
    }

    @Test
    fun `malformed envelope and invalid JSON fields return Corrupted and delete the file`() = runTest {
        val cipher = SoftwareAesGcmTokenCipher()
        val store = FileDeviceTokenStore(context, cipher, json, StandardTestDispatcher(testScheduler))

        val malformedEnvelopes = listOf(
            byteArrayOf(1),
            byteArrayOf(2, 12, 0, 1, 2),
            byteArrayOf(1, 0, 1, 2, 3),
            byteArrayOf(1, 20, 1, 2, 3),
        )
        for (payload in malformedEnvelopes) {
            tokenFile.writeBytes(payload)
            assertEquals(TokenReadResult.Corrupted, store.read())
            assertFalse(tokenFile.exists())
        }

        // Valid AES-GCM envelope containing invalid UTF-8 and blank fields.
        val badPayloads = listOf(
            byteArrayOf(0xFF.toByte(), 0xFE.toByte(), 0xFD.toByte()),
            """{"token":"","device_id":"id-1","device_name":"Phone"}""".toByteArray(),
            """{"token":"tok","device_id":" ","device_name":"Phone"}""".toByteArray(),
            """{"not":"valid"}""".toByteArray(),
        )
        for (plaintext in badPayloads) {
            val enc = cipher.encrypt(plaintext, FileDeviceTokenStore.ASSOCIATED_DATA)
            val envelope = byteArrayOf(1, enc.iv.size.toByte()) + enc.iv + enc.ciphertext
            tokenFile.writeBytes(envelope)
            assertEquals(TokenReadResult.Corrupted, store.read())
            assertFalse(tokenFile.exists())
        }
    }

    @Test
    fun `cold start caches loaded session and clearIfTokenMatches only clears exact match`() = runTest {
        val cipher = SoftwareAesGcmTokenCipher()
        val writerStore = FileDeviceTokenStore(context, cipher, json, StandardTestDispatcher(testScheduler))
        val session = StoredDeviceSession(
            token = "synthetic-current-token",
            deviceId = "55555555-5555-4555-8555-555555555555",
            deviceName = "Pixel 8",
        )
        writerStore.write(session)

        val coldStore = FileDeviceTokenStore(context, cipher, json, StandardTestDispatcher(testScheduler))
        val decryptCallsBefore = cipher.decryptCalls

        assertEquals(TokenReadResult.Present(session), coldStore.readIfUninitializedBlocking())
        assertEquals(decryptCallsBefore + 1, cipher.decryptCalls)

        // Second interceptor read uses in-memory cache without re-decrypting.
        assertEquals(TokenReadResult.Present(session), coldStore.readIfUninitializedBlocking())
        assertEquals(decryptCallsBefore + 1, cipher.decryptCalls)

        assertFalse(coldStore.clearIfTokenMatchesBlocking("synthetic-stale-token"))
        assertTrue(tokenFile.exists())

        assertTrue(coldStore.clearIfTokenMatchesBlocking("synthetic-current-token"))
        assertFalse(tokenFile.exists())
        assertEquals(TokenReadResult.Absent, coldStore.readIfUninitializedBlocking())

        assertNotEquals("synthetic-current-token", session.toString())
    }

    @Test
    fun `clear removes file and resets cache`() = runTest {
        val cipher = SoftwareAesGcmTokenCipher()
        val store = FileDeviceTokenStore(context, cipher, json, StandardTestDispatcher(testScheduler))
        store.write(StoredDeviceSession("synthetic-tok", "id-1", "Pixel 8"))

        store.clear()

        assertFalse(tokenFile.exists())
        assertNull((store.readIfUninitializedBlocking() as? TokenReadResult.Present))
        assertEquals(TokenReadResult.Absent, store.read())
    }

    @Test
    fun `ProviderException on decrypt returns Corrupted, deletes file and clears cache`() = runTest {
        val writerCipher = SoftwareAesGcmTokenCipher()
        val dispatcher = StandardTestDispatcher(testScheduler)
        val writerStore = FileDeviceTokenStore(context, writerCipher, json, dispatcher)
        writerStore.write(StoredDeviceSession("synthetic-tok", "id-1", "Pixel 8"))

        val failingCipher = object : TokenCipher {
            override fun encrypt(plaintext: ByteArray, associatedData: ByteArray) =
                writerCipher.encrypt(plaintext, associatedData)

            override fun decrypt(payload: EncryptedPayload, associatedData: ByteArray): ByteArray =
                throw ProviderException("synthetic keystore failure")
        }
        val readerStore = FileDeviceTokenStore(context, failingCipher, json, dispatcher)

        assertEquals(TokenReadResult.Corrupted, readerStore.read())
        assertFalse(tokenFile.exists())
        assertEquals(TokenReadResult.Absent, readerStore.readIfUninitializedBlocking())
    }
}
