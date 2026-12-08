package au.com.callready.data.auth

import android.security.keystore.BackendBusyException
import androidx.test.ext.junit.runners.AndroidJUnit4
import java.security.InvalidKeyException
import java.security.KeyStoreException
import java.security.ProviderException
import java.security.SecureRandom
import java.security.UnrecoverableKeyException
import javax.crypto.AEADBadTagException
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Tests [AndroidKeystoreTokenCipher] recovery and busy-key preservation using the internal
 * [KeystoreCipherBackend] seam with real JCE AES-256-GCM keys.
 */
@RunWith(AndroidJUnit4::class)
class AndroidKeystoreTokenCipherTest {

    private class FakeKeystoreBackend : KeystoreCipherBackend {
        private val keys = linkedMapOf<String, SecretKey>()
        private val random = SecureRandom()

        var loadFailure: Throwable? = null
        var encryptFailure: Throwable? = null
        var failEncryptOnceOnly: Boolean = true
        val deletedAliases = mutableListOf<String>()
        val generatedAliases = mutableListOf<String>()

        fun putExistingKey(alias: String = AndroidKeystoreTokenCipher.KEY_ALIAS): SecretKey {
            val key = newAes256Key()
            keys[alias] = key
            return key
        }

        fun storedKey(alias: String = AndroidKeystoreTokenCipher.KEY_ALIAS): SecretKey? = keys[alias]

        override fun loadKey(alias: String): SecretKey? {
            loadFailure?.let {
                loadFailure = null
                throw it
            }
            return keys[alias]
        }

        override fun generateKey(alias: String): SecretKey {
            generatedAliases += alias
            val key = newAes256Key()
            keys[alias] = key
            return key
        }

        override fun deleteKey(alias: String) {
            deletedAliases += alias
            keys.remove(alias)
        }

        override fun encryptWithKey(
            key: SecretKey,
            plaintext: ByteArray,
            associatedData: ByteArray,
        ): EncryptedPayload {
            encryptFailure?.let { failure ->
                if (failEncryptOnceOnly) {
                    encryptFailure = null
                }
                throw failure
            }
            val iv = ByteArray(12).also { random.nextBytes(it) }
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.ENCRYPT_MODE, key, GCMParameterSpec(128, iv))
            cipher.updateAAD(associatedData)
            return EncryptedPayload(iv = iv, ciphertext = cipher.doFinal(plaintext))
        }

        override fun decryptWithKey(
            key: SecretKey,
            payload: EncryptedPayload,
            associatedData: ByteArray,
        ): ByteArray {
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, payload.iv))
            cipher.updateAAD(associatedData)
            return cipher.doFinal(payload.ciphertext)
        }

        private fun newAes256Key(): SecretKey =
            KeyGenerator.getInstance("AES").apply { init(256) }.generateKey()
    }

    private val associatedData = "aad:v1".toByteArray()

    @Test
    fun `normal encrypt and decrypt round-trip creates and reuses KEY_ALIAS`() {
        val backend = FakeKeystoreBackend()
        val cipher = AndroidKeystoreTokenCipher(backend)
        val plaintext = "synthetic-token-payload".toByteArray()

        val encrypted = cipher.encrypt(plaintext, associatedData)
        val firstKey = backend.storedKey()
        assertNotNull(firstKey)
        assertEquals(listOf(AndroidKeystoreTokenCipher.KEY_ALIAS), backend.generatedAliases)
        assertTrue(backend.deletedAliases.isEmpty())

        assertArrayEquals(plaintext, cipher.decrypt(encrypted, associatedData))

        // Second encrypt reuses the existing key without regenerating.
        val secondEncrypted = cipher.encrypt(plaintext, associatedData)
        assertSame(firstKey, backend.storedKey())
        assertEquals(1, backend.generatedAliases.size)
        assertArrayEquals(plaintext, cipher.decrypt(secondEncrypted, associatedData))

        // Wrong AAD fails authentication tag check.
        val aadError = runCatching { cipher.decrypt(encrypted, "wrong-aad".toByteArray()) }.exceptionOrNull()
        assertTrue(aadError is AEADBadTagException)
    }

    @Test
    fun `encrypt recovers when loadKey throws UnrecoverableKeyException or non-busy ProviderException`() {
        val failures = listOf(
            UnrecoverableKeyException("synthetic unrecoverable key"),
            ProviderException("synthetic keystore corruption"),
        )
        for (failure in failures) {
            val backend = FakeKeystoreBackend()
            val oldKey = backend.putExistingKey()
            backend.loadFailure = failure
            val cipher = AndroidKeystoreTokenCipher(backend)
            val plaintext = "synthetic-token-after-load-recovery".toByteArray()

            val payload = cipher.encrypt(plaintext, associatedData)

            assertEquals(listOf(AndroidKeystoreTokenCipher.KEY_ALIAS), backend.deletedAliases)
            assertEquals(listOf(AndroidKeystoreTokenCipher.KEY_ALIAS), backend.generatedAliases)
            assertFalse(oldKey === backend.storedKey())
            assertArrayEquals(plaintext, cipher.decrypt(payload, associatedData))
        }
    }

    @Test
    fun `encrypt recovers when existing key throws InvalidKeyException, UnrecoverableKeyException or ProviderException`() {
        val failures = listOf(
            InvalidKeyException("synthetic invalid key"),
            UnrecoverableKeyException("synthetic unrecoverable key on encrypt"),
            ProviderException("synthetic provider failure on encrypt"),
        )
        for (failure in failures) {
            val backend = FakeKeystoreBackend()
            val oldKey = backend.putExistingKey()
            backend.encryptFailure = failure
            val cipher = AndroidKeystoreTokenCipher(backend)
            val plaintext = "synthetic-token-after-encrypt-recovery".toByteArray()

            val payload = cipher.encrypt(plaintext, associatedData)

            assertEquals(listOf(AndroidKeystoreTokenCipher.KEY_ALIAS), backend.deletedAliases)
            assertEquals(listOf(AndroidKeystoreTokenCipher.KEY_ALIAS), backend.generatedAliases)
            assertFalse(oldKey === backend.storedKey())
            assertArrayEquals(plaintext, cipher.decrypt(payload, associatedData))
        }
    }

    @Test
    fun `BackendBusyException during load or encrypt preserves existing KEY_ALIAS`() {
        val backendOnLoad = FakeKeystoreBackend()
        val healthyKey1 = backendOnLoad.putExistingKey()
        backendOnLoad.loadFailure = BackendBusyException(50L, "synthetic keystore busy on load")
        val cipherOnLoad = AndroidKeystoreTokenCipher(backendOnLoad)

        val loadBusyError = runCatching {
            cipherOnLoad.encrypt("synthetic".toByteArray(), associatedData)
        }.exceptionOrNull()
        assertTrue(loadBusyError is BackendBusyException)
        assertTrue(backendOnLoad.deletedAliases.isEmpty())
        assertTrue(backendOnLoad.generatedAliases.isEmpty())
        assertSame(healthyKey1, backendOnLoad.storedKey())

        val backendOnEncrypt = FakeKeystoreBackend()
        val healthyKey2 = backendOnEncrypt.putExistingKey()
        backendOnEncrypt.encryptFailure = BackendBusyException(50L, "synthetic keystore busy on encrypt")
        val cipherOnEncrypt = AndroidKeystoreTokenCipher(backendOnEncrypt)

        val encryptBusyError = runCatching {
            cipherOnEncrypt.encrypt("synthetic".toByteArray(), associatedData)
        }.exceptionOrNull()
        assertTrue(encryptBusyError is BackendBusyException)
        assertTrue(backendOnEncrypt.deletedAliases.isEmpty())
        assertTrue(backendOnEncrypt.generatedAliases.isEmpty())
        assertSame(healthyKey2, backendOnEncrypt.storedKey())
    }

    @Test
    fun `decrypt throws KeyStoreException when KEY_ALIAS is absent and does not generate a key`() {
        val backend = FakeKeystoreBackend()
        val cipher = AndroidKeystoreTokenCipher(backend)

        val error = runCatching {
            cipher.decrypt(EncryptedPayload(ByteArray(12), ByteArray(32)), associatedData)
        }.exceptionOrNull()

        assertTrue(error is KeyStoreException)
        assertNull(backend.storedKey())
        assertTrue(backend.generatedAliases.isEmpty())
    }
}
