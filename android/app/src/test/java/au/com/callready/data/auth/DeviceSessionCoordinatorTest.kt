package au.com.callready.data.auth

import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Deterministic concurrency and state-machine tests for [DeviceSessionCoordinator] proving that
 * storage I/O and `authState` updates are unified under one lock with a monotonic session
 * generation (closing the S4-2 split-lock startup window).
 */
class DeviceSessionCoordinatorTest {

    private class BlockingFakeTokenStore(
        initial: StoredDeviceSession? = null,
    ) : DeviceTokenStore {
        private val lock = Any()
        private var stored: StoredDeviceSession? = initial
        private var returnCorruptedOnNextRead = false

        var onReadBlockingEntered: (() -> Unit)? = null
        var onWriteBlockingEntered: (() -> Unit)? = null

        fun setCorruptedNextRead() {
            synchronized(lock) {
                returnCorruptedOnNextRead = true
            }
        }

        override suspend fun read(): TokenReadResult = readBlocking()
        override suspend fun write(session: StoredDeviceSession) = writeBlocking(session)
        override suspend fun clear() = clearBlocking()
        override suspend fun clearIfTokenMatches(expectedToken: String): Boolean =
            clearIfTokenMatchesBlocking(expectedToken)

        override fun readBlocking(): TokenReadResult {
            onReadBlockingEntered?.invoke()
            return synchronized(lock) {
                if (returnCorruptedOnNextRead) {
                    returnCorruptedOnNextRead = false
                    stored = null
                    TokenReadResult.Corrupted
                } else {
                    stored?.let { TokenReadResult.Present(it) } ?: TokenReadResult.Absent
                }
            }
        }

        override fun writeBlocking(session: StoredDeviceSession) {
            onWriteBlockingEntered?.invoke()
            synchronized(lock) {
                stored = session
            }
        }

        override fun clearBlocking() {
            synchronized(lock) {
                stored = null
            }
        }

        override fun readIfUninitializedBlocking(): TokenReadResult = synchronized(lock) {
            if (returnCorruptedOnNextRead) {
                returnCorruptedOnNextRead = false
                stored = null
                TokenReadResult.Corrupted
            } else {
                stored?.let { TokenReadResult.Present(it) } ?: TokenReadResult.Absent
            }
        }

        override fun clearIfTokenMatchesBlocking(expectedToken: String): Boolean = synchronized(lock) {
            if (stored?.token == expectedToken) {
                stored = null
                true
            } else {
                false
            }
        }
    }

    @Test
    fun `refreshFromStorage holding stateLock cannot be interleaved by onTokenRejected before authState updates`() = runBlocking {
        val session = StoredDeviceSession("synthetic-race-tok-1", "dev-1", "Pixel 8")
        val store = BlockingFakeTokenStore(initial = session)
        val coordinator = DeviceSessionCoordinator(store, Dispatchers.IO)

        val enteredRead = CountDownLatch(1)
        val releaseRead = CountDownLatch(1)
        val rejectionObservedAfterLock = AtomicReference<Boolean>(false)

        store.onReadBlockingEntered = {
            enteredRead.countDown()
            assertTrue(releaseRead.await(5, TimeUnit.SECONDS))
        }

        val refreshJob = async(Dispatchers.IO) {
            coordinator.refreshFromStorage()
        }
        assertTrue(enteredRead.await(5, TimeUnit.SECONDS))

        // Start onTokenRejected while refreshFromStorage is paused inside readBlocking().
        // Because stateLock spans both readBlocking() and _authState update, onTokenRejected must
        // block until refreshFromStorage finishes, and then overwrite SignedIn with TokenRejected.
        val rejectJob = async(Dispatchers.IO) {
            coordinator.onTokenRejected(session.token)
            rejectionObservedAfterLock.set(
                coordinator.authState.value == AuthState.SignedOut(SignOutReason.TokenRejected),
            )
        }

        // Wait briefly to confirm rejectJob did not bypass stateLock while refreshFromStorage held it.
        Thread.sleep(60)
        assertEquals(AuthState.Loading, coordinator.authState.value)

        releaseRead.countDown()
        refreshJob.await()
        rejectJob.await()

        assertTrue(rejectionObservedAfterLock.get())
        assertEquals(AuthState.SignedOut(SignOutReason.TokenRejected), coordinator.authState.value)
        assertEquals(TokenReadResult.Absent, store.readBlocking())
    }

    @Test
    fun `saveSignedInSession holding stateLock prevents stale onTokenRejected from clearing newer session`() = runBlocking {
        val oldSession = StoredDeviceSession("synthetic-old-tok", "dev-1", "Pixel 8")
        val newSession = StoredDeviceSession("synthetic-new-tok", "dev-2", "Pixel 9")
        val store = BlockingFakeTokenStore(initial = oldSession)
        val coordinator = DeviceSessionCoordinator(store, Dispatchers.IO)
        coordinator.refreshFromStorage()

        val enteredWrite = CountDownLatch(1)
        val releaseWrite = CountDownLatch(1)
        store.onWriteBlockingEntered = {
            enteredWrite.countDown()
            assertTrue(releaseWrite.await(5, TimeUnit.SECONDS))
        }

        val saveJob = async(Dispatchers.IO) {
            coordinator.saveSignedInSession(newSession)
        }
        assertTrue(enteredWrite.await(5, TimeUnit.SECONDS))

        val staleRejectJob = async(Dispatchers.IO) {
            coordinator.onTokenRejected(oldSession.token)
        }

        Thread.sleep(60)
        releaseWrite.countDown()
        saveJob.await()
        staleRejectJob.await()

        assertEquals(AuthState.SignedIn("dev-2", "Pixel 9"), coordinator.authState.value)
        assertEquals(TokenReadResult.Present(newSession), store.readBlocking())
    }

    @Test
    fun `refreshFromStorage seeing Absent preserves TokenRejected, SignedOutByUser and UnreadableToken`() = runTest {
        val dispatcher = StandardTestDispatcher(testScheduler)

        // TokenRejected
        val rejectedStore = BlockingFakeTokenStore(StoredDeviceSession("tok-1", "dev-1", "Pixel 8"))
        val rejectedCoord = DeviceSessionCoordinator(rejectedStore, dispatcher)
        rejectedCoord.refreshFromStorage()
        rejectedCoord.onTokenRejected("tok-1")
        assertEquals(AuthState.SignedOut(SignOutReason.TokenRejected), rejectedCoord.authState.value)
        rejectedCoord.refreshFromStorage()
        assertEquals(AuthState.SignedOut(SignOutReason.TokenRejected), rejectedCoord.authState.value)

        // SignedOutByUser
        val signedOutStore = BlockingFakeTokenStore(StoredDeviceSession("tok-2", "dev-1", "Pixel 8"))
        val signedOutCoord = DeviceSessionCoordinator(signedOutStore, dispatcher)
        signedOutCoord.refreshFromStorage()
        signedOutCoord.clearTokenOnly()
        signedOutCoord.markSignedOutByUser()
        assertEquals(AuthState.SignedOut(SignOutReason.SignedOutByUser), signedOutCoord.authState.value)
        signedOutCoord.refreshFromStorage()
        assertEquals(AuthState.SignedOut(SignOutReason.SignedOutByUser), signedOutCoord.authState.value)

        // UnreadableToken
        val corruptStore = BlockingFakeTokenStore().apply { setCorruptedNextRead() }
        val corruptCoord = DeviceSessionCoordinator(corruptStore, dispatcher)
        corruptCoord.refreshFromStorage()
        assertEquals(AuthState.SignedOut(SignOutReason.UnreadableToken), corruptCoord.authState.value)
        corruptCoord.refreshFromStorage()
        assertEquals(AuthState.SignedOut(SignOutReason.UnreadableToken), corruptCoord.authState.value)
    }

    @Test
    fun `activeSessionSnapshot and isSessionStillActive track monotonic generation and redact token`() = runTest {
        val dispatcher = StandardTestDispatcher(testScheduler)
        val session1 = StoredDeviceSession("synthetic-secret-token-alpha", "dev-1", "Pixel 8")
        val store = BlockingFakeTokenStore(initial = session1)
        val coordinator = DeviceSessionCoordinator(store, dispatcher)

        // Cold start from Loading -> SignedIn via activeSessionSnapshot()
        val snap1 = coordinator.activeSessionSnapshot()
        assertNotNull(snap1)
        assertEquals(AuthState.SignedIn("dev-1", "Pixel 8"), coordinator.authState.value)
        assertTrue(coordinator.isSessionStillActive(snap1!!))
        assertFalse(snap1.toString().contains("synthetic-secret-token-alpha"))
        assertTrue(snap1.toString().contains("redacted"))

        // Re-reading same active session via refreshFromStorage preserves snapshot validity
        coordinator.refreshFromStorage()
        assertTrue(coordinator.isSessionStillActive(snap1))

        // clearTokenOnly invalidates snap1 immediately (even before markSignedOutByUser)
        coordinator.clearTokenOnly()
        assertFalse(coordinator.isSessionStillActive(snap1))
        assertNull(coordinator.activeSessionSnapshot())

        // Saving a new session increments generation
        val session2 = StoredDeviceSession("synthetic-secret-token-beta", "dev-2", "Pixel 9")
        coordinator.saveSignedInSession(session2)
        val snap2 = coordinator.activeSessionSnapshot()
        assertNotNull(snap2)
        assertTrue(snap2!!.generation > snap1.generation)
        assertTrue(coordinator.isSessionStillActive(snap2))

        // Saving again invalidates snap2 even if same token string were reused
        coordinator.saveSignedInSession(session2)
        assertFalse(coordinator.isSessionStillActive(snap2))
        val snap3 = coordinator.activeSessionSnapshot()!!
        assertTrue(snap3.generation > snap2.generation)

        // onTokenRejected invalidates snap3
        coordinator.onTokenRejected(session2.token)
        assertFalse(coordinator.isSessionStillActive(snap3))
        assertNull(coordinator.activeSessionSnapshot())
    }
}
