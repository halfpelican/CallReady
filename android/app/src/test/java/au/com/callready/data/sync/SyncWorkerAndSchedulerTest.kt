package au.com.callready.data.sync

import android.content.Context
import android.os.Looper
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.work.Configuration
import androidx.work.ListenableWorker
import androidx.work.NetworkType
import androidx.work.WorkInfo
import androidx.work.WorkManager
import androidx.work.WorkerFactory
import androidx.work.WorkerParameters
import androidx.work.testing.SynchronousExecutor
import androidx.work.testing.TestListenableWorkerBuilder
import androidx.work.testing.WorkManagerTestInitHelper
import au.com.callready.CallReadyApplication
import au.com.callready.data.auth.DeviceSessionCoordinator
import au.com.callready.data.auth.DeviceTokenStore
import au.com.callready.data.auth.StoredDeviceSession
import au.com.callready.data.auth.TokenReadResult
import java.time.Clock
import java.time.Instant
import java.time.ZoneId
import java.time.ZoneOffset
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.runTest
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf

/**
 * Robolectric tests for [WorkManagerSyncScheduler], [SyncWorker], [SyncCoordinator], and
 * [CallReadyApplication]'s lazy WorkManager + HiltWorkerFactory wiring (CR-06, C-26).
 */
@RunWith(AndroidJUnit4::class)
class SyncWorkerAndSchedulerTest {

    private val context: Context = ApplicationProvider.getApplicationContext()
    private var initializedTestWorkManager = false

    private class MutableClock(var current: Instant) : Clock() {
        override fun getZone(): ZoneId = ZoneOffset.UTC
        override fun withZone(zone: ZoneId?): Clock = this
        override fun instant(): Instant = current
    }

    private class InMemoryTokenStore(
        initial: StoredDeviceSession? = null,
    ) : DeviceTokenStore {
        private var stored: StoredDeviceSession? = initial

        override suspend fun read(): TokenReadResult = readBlocking()
        override suspend fun write(session: StoredDeviceSession) = writeBlocking(session)
        override suspend fun clear() = clearBlocking()
        override suspend fun clearIfTokenMatches(expectedToken: String): Boolean =
            clearIfTokenMatchesBlocking(expectedToken)

        override fun readBlocking(): TokenReadResult =
            stored?.let { TokenReadResult.Present(it) } ?: TokenReadResult.Absent

        override fun writeBlocking(session: StoredDeviceSession) {
            stored = session
        }

        override fun clearBlocking() {
            stored = null
        }

        override fun readIfUninitializedBlocking(): TokenReadResult = readBlocking()

        override fun clearIfTokenMatchesBlocking(expectedToken: String): Boolean =
            if (stored?.token == expectedToken) {
                stored = null
                true
            } else {
                false
            }
    }

    private class FakeSyncRepository : SyncRepository {
        var calls = 0
        var nextOutcome: SyncOutcome = SyncOutcome.Success
        var gate: CompletableDeferred<Unit>? = null
        val gatesQueue = ArrayDeque<CompletableDeferred<Unit>>()
        val outcomesQueue = ArrayDeque<SyncOutcome>()

        override suspend fun syncCache(): SyncOutcome {
            calls++
            val outcome = if (outcomesQueue.isNotEmpty()) outcomesQueue.removeFirst() else nextOutcome
            val activeGate = if (gatesQueue.isNotEmpty()) gatesQueue.removeFirst() else gate
            activeGate?.await()
            return outcome
        }
    }

    private class FakeOutboxRetryRunner : OutboxRetryRunner {
        var calls = 0
        var nextOutcome: OutboxDrainOutcome = OutboxDrainOutcome.Empty
        val outcomesQueue = ArrayDeque<OutboxDrainOutcome>()

        override suspend fun drainOutbox(): OutboxDrainOutcome {
            calls++
            return if (outcomesQueue.isNotEmpty()) outcomesQueue.removeFirst() else nextOutcome
        }
    }

    private class RecordingScheduler : SyncWorkScheduler {
        var periodicCalls = 0
        var cancelRetryCalls = 0
        val cancelCounterpartCalls = mutableListOf<Int>()
        var cancelAllCalls = 0
        val delayedRetries = mutableListOf<Pair<Long, Int>>()

        override fun schedulePeriodicSync() {
            periodicCalls++
        }

        override fun scheduleDelayedRetry(delaySeconds: Long, nextAttempt: Int) {
            delayedRetries += delaySeconds to nextAttempt
        }

        override fun cancelRetryWork() {
            cancelRetryCalls++
        }

        override fun cancelCompletedRetryCounterpart(activeAttempt: Int) {
            cancelCounterpartCalls += activeAttempt
        }

        override fun cancelAll() {
            cancelAllCalls++
        }
    }

    @After
    fun tearDown() {
        shadowOf(Looper.getMainLooper()).idle()
        if (initializedTestWorkManager) {
            WorkManagerTestInitHelper.closeWorkDatabase()
        }
    }

    @Test
    fun `CallReadyApplication leaves WorkManager uninitialized on cold start and exposes HiltWorkerFactory for SyncWorker`() {
        assertFalse(
            "WorkManager must remain uninitialized on cold Application.onCreate without Activity start",
            WorkManager.isInitialized(),
        )
        val app = context as CallReadyApplication
        val config = app.workManagerConfiguration
        assertNotNull(config.workerFactory)

        // Init test WorkManager with app's HiltWorkerFactory to confirm KSP generated SyncWorker binding.
        initializeTestWorkManager(app.workerFactory)
        val worker = TestListenableWorkerBuilder<SyncWorker>(context)
            .setWorkerFactory(app.workerFactory)
            .build()
        assertEquals(SyncWorker::class.java, worker.javaClass)
    }

    @Test
    fun `schedulePeriodicSync uses 1-hour interval, CONNECTED constraint and KEEP policy`() {
        val syncRepo = FakeSyncRepository()
        val coordinator = createCoordinator(
            tokenStore = InMemoryTokenStore(StoredDeviceSession("synthetic-wm-tok", "dev-1", "Pixel 8")),
            syncRepository = syncRepo,
            scheduler = WorkManagerSyncScheduler(context),
        )
        initializeTestWorkManager(testWorkerFactory(coordinator))

        val scheduler = WorkManagerSyncScheduler(context)
        scheduler.schedulePeriodicSync()

        val wm = WorkManager.getInstance(context)
        val firstInfos = wm.getWorkInfosForUniqueWork(SyncWorkScheduler.PERIODIC_SYNC_WORK_NAME).get()
        assertEquals(1, firstInfos.size)
        val firstInfo = firstInfos.single()
        assertEquals(WorkInfo.State.ENQUEUED, firstInfo.state)
        assertEquals(NetworkType.CONNECTED, firstInfo.constraints.requiredNetworkType)
        assertEquals(
            TimeUnit.HOURS.toMillis(SyncWorkScheduler.PERIODIC_SYNC_INTERVAL_HOURS),
            firstInfo.periodicityInfo?.repeatIntervalMillis,
        )

        // Second call with KEEP keeps the exact same work UUID.
        scheduler.schedulePeriodicSync()
        val secondInfos = wm.getWorkInfosForUniqueWork(SyncWorkScheduler.PERIODIC_SYNC_WORK_NAME).get()
        assertEquals(1, secondInfos.size)
        assertEquals(firstInfo.id, secondInfos.single().id)
    }

    @Test
    fun `delayed retry alternates unique names so running SyncWorker never cancels itself on 429`() {
        val tokenStore = InMemoryTokenStore(StoredDeviceSession("synthetic-429-tok", "dev-1", "Pixel 8"))
        val syncRepo = FakeSyncRepository().apply {
            outcomesQueue.addLast(SyncOutcome.RateLimited(SyncThrottleReason.SyncBusy, 60L))
            outcomesQueue.addLast(SyncOutcome.RateLimited(SyncThrottleReason.RateLimit, 45L))
            outcomesQueue.addLast(SyncOutcome.Success)
        }
        val scheduler = WorkManagerSyncScheduler(context)
        val coordinator = createCoordinator(
            tokenStore = tokenStore,
            syncRepository = syncRepo,
            scheduler = scheduler,
        )
        initializeTestWorkManager(testWorkerFactory(coordinator))
        val wm = WorkManager.getInstance(context)
        val testDriver = WorkManagerTestInitHelper.getTestDriver(context)!!

        // Schedule attempt 1 (from foreground 429) -> RETRY_SYNC_WORK_NAME
        scheduler.scheduleDelayedRetry(delaySeconds = 60L, nextAttempt = 1)
        val attempt1Info = wm.getWorkInfosForUniqueWork(SyncWorkScheduler.RETRY_SYNC_WORK_NAME).get().single()
        assertEquals(WorkInfo.State.ENQUEUED, attempt1Info.state)
        assertEquals(NetworkType.CONNECTED, attempt1Info.constraints.requiredNetworkType)
        assertEquals(60_000L, attempt1Info.initialDelayMillis)

        // Drive attempt 1 -> hits 429 -> schedules attempt 2 on RETRY_SYNC_ALT_WORK_NAME without cancelling attempt 1
        testDriver.setAllConstraintsMet(attempt1Info.id)
        testDriver.setInitialDelayMet(attempt1Info.id)

        val attempt1After = awaitUniqueWorkFinished(wm, SyncWorkScheduler.RETRY_SYNC_WORK_NAME)
        assertEquals(
            "Running attempt 1 worker must finish SUCCEEDED rather than CANCELLED",
            WorkInfo.State.SUCCEEDED,
            attempt1After.state,
        )

        val attempt2Info = awaitUniqueWorkEnqueued(wm, SyncWorkScheduler.RETRY_SYNC_ALT_WORK_NAME)
        assertEquals(WorkInfo.State.ENQUEUED, attempt2Info.state)
        assertEquals(60_000L, attempt2Info.initialDelayMillis)

        // Drive attempt 2 -> hits 429 (45s) -> schedules attempt 3 on RETRY_SYNC_WORK_NAME without cancelling attempt 2
        testDriver.setAllConstraintsMet(attempt2Info.id)
        testDriver.setInitialDelayMet(attempt2Info.id)

        val attempt2After = awaitUniqueWorkFinished(wm, SyncWorkScheduler.RETRY_SYNC_ALT_WORK_NAME)
        assertEquals(
            "Running attempt 2 worker must finish SUCCEEDED rather than CANCELLED",
            WorkInfo.State.SUCCEEDED,
            attempt2After.state,
        )

        val attempt3Info = awaitUniqueWorkEnqueued(wm, SyncWorkScheduler.RETRY_SYNC_WORK_NAME)
        assertEquals(WorkInfo.State.ENQUEUED, attempt3Info.state)
        assertEquals(45_000L, attempt3Info.initialDelayMillis)

        // Drive attempt 3 -> hits Success -> finishes SUCCEEDED
        testDriver.setAllConstraintsMet(attempt3Info.id)
        testDriver.setInitialDelayMet(attempt3Info.id)

        val attempt3After = awaitUniqueWorkFinished(wm, SyncWorkScheduler.RETRY_SYNC_WORK_NAME)
        assertEquals(WorkInfo.State.SUCCEEDED, attempt3After.state)
        assertEquals(3, syncRepo.calls)
    }

    @Test
    fun `cancelRetryWork spares periodic work while cancelAll cancels periodic and both retry names`() {
        val scheduler = WorkManagerSyncScheduler(context)
        val coordinator = createCoordinator(
            tokenStore = InMemoryTokenStore(StoredDeviceSession("synthetic-cancel-tok", "dev-1", "Pixel 8")),
            scheduler = scheduler,
        )
        initializeTestWorkManager(testWorkerFactory(coordinator))
        val wm = WorkManager.getInstance(context)

        scheduler.schedulePeriodicSync()
        scheduler.scheduleDelayedRetry(delaySeconds = 60L, nextAttempt = 1)
        scheduler.scheduleDelayedRetry(delaySeconds = 60L, nextAttempt = 2)

        scheduler.cancelRetryWork()
        assertEquals(
            WorkInfo.State.ENQUEUED,
            wm.getWorkInfosForUniqueWork(SyncWorkScheduler.PERIODIC_SYNC_WORK_NAME).get().single().state,
        )
        assertEquals(
            WorkInfo.State.CANCELLED,
            wm.getWorkInfosForUniqueWork(SyncWorkScheduler.RETRY_SYNC_WORK_NAME).get().single().state,
        )
        assertEquals(
            WorkInfo.State.CANCELLED,
            wm.getWorkInfosForUniqueWork(SyncWorkScheduler.RETRY_SYNC_ALT_WORK_NAME).get().single().state,
        )

        scheduler.cancelAll()
        assertEquals(
            WorkInfo.State.CANCELLED,
            wm.getWorkInfosForUniqueWork(SyncWorkScheduler.PERIODIC_SYNC_WORK_NAME).get().single().state,
        )
    }

    @Test
    fun `SyncWorker maps every BackgroundSyncOutcome including rate limit attempt cap and transient retry cap`() = runBlocking {
        // Success -> Result.success()
        run {
            val tokenStore = InMemoryTokenStore(StoredDeviceSession("tok", "dev-1", "Pixel 8"))
            val syncRepo = FakeSyncRepository().apply { nextOutcome = SyncOutcome.Success }
            val scheduler = RecordingScheduler()
            val coordinator = createCoordinator(tokenStore, syncRepo, scheduler = scheduler)
            val worker = TestListenableWorkerBuilder<SyncWorker>(context)
                .setWorkerFactory(testWorkerFactory(coordinator))
                .build()
            assertEquals(ListenableWorker.Result.success(), worker.doWork())
            assertEquals(1, scheduler.cancelRetryCalls)
        }

        // Unauthorized -> SyncCoordinator calls cancelAll(), worker returns Result.success()
        run {
            val tokenStore = InMemoryTokenStore(StoredDeviceSession("tok", "dev-1", "Pixel 8"))
            val syncRepo = FakeSyncRepository().apply { nextOutcome = SyncOutcome.Unauthorized }
            val scheduler = RecordingScheduler()
            val coordinator = createCoordinator(tokenStore, syncRepo, scheduler = scheduler)
            val worker = TestListenableWorkerBuilder<SyncWorker>(context)
                .setWorkerFactory(testWorkerFactory(coordinator))
                .build()
            assertEquals(ListenableWorker.Result.success(), worker.doWork())
            assertEquals(1, scheduler.cancelAllCalls)
        }

        // SignedOut -> SyncCoordinator calls cancelAll(), worker returns Result.success()
        run {
            val tokenStore = InMemoryTokenStore(initial = null)
            val scheduler = RecordingScheduler()
            val coordinator = createCoordinator(tokenStore, scheduler = scheduler)
            val worker = TestListenableWorkerBuilder<SyncWorker>(context)
                .setWorkerFactory(testWorkerFactory(coordinator))
                .build()
            assertEquals(ListenableWorker.Result.success(), worker.doWork())
            assertEquals(1, scheduler.cancelAllCalls)
        }

        // RateLimited at attempt 0 -> schedules attempt 1; at attempt 5 (cap) -> does not schedule attempt 6
        run {
            val tokenStore = InMemoryTokenStore(StoredDeviceSession("tok", "dev-1", "Pixel 8"))
            val syncRepo = FakeSyncRepository().apply {
                nextOutcome = SyncOutcome.RateLimited(SyncThrottleReason.SyncInFlight, 60L)
            }
            val scheduler = RecordingScheduler()
            val coordinator = createCoordinator(tokenStore, syncRepo, scheduler = scheduler)
            val factory = testWorkerFactory(coordinator)

            val worker0 = TestListenableWorkerBuilder<SyncWorker>(context)
                .setWorkerFactory(factory)
                .build()
            assertEquals(ListenableWorker.Result.success(), worker0.doWork())
            assertEquals(listOf(60L to 1), scheduler.delayedRetries)

            val worker5 = TestListenableWorkerBuilder<SyncWorker>(context)
                .setWorkerFactory(factory)
                .setInputData(
                    androidx.work.Data.Builder()
                        .putInt(SyncWorkScheduler.KEY_RATE_LIMIT_RETRY_ATTEMPT, SyncWorkScheduler.MAX_RATE_LIMIT_RETRY_ATTEMPTS)
                        .build(),
                )
                .build()
            assertEquals(ListenableWorker.Result.success(), worker5.doWork())
            assertEquals(1, scheduler.delayedRetries.size)
        }

        // TransientFailure -> Result.retry() when runAttemptCount < 3, Result.failure() at 3
        run {
            val tokenStore = InMemoryTokenStore(StoredDeviceSession("tok", "dev-1", "Pixel 8"))
            val syncRepo = FakeSyncRepository().apply { nextOutcome = SyncOutcome.NetworkError }
            val scheduler = RecordingScheduler()
            val coordinator = createCoordinator(tokenStore, syncRepo, scheduler = scheduler)
            val factory = testWorkerFactory(coordinator)

            val retryWorker = TestListenableWorkerBuilder<SyncWorker>(context)
                .setWorkerFactory(factory)
                .setRunAttemptCount(2)
                .build()
            assertEquals(ListenableWorker.Result.retry(), retryWorker.doWork())

            val cappedWorker = TestListenableWorkerBuilder<SyncWorker>(context)
                .setWorkerFactory(factory)
                .setRunAttemptCount(SyncWorkScheduler.MAX_TRANSIENT_WORKER_RETRIES)
                .build()
            assertEquals(ListenableWorker.Result.failure(), cappedWorker.doWork())
        }

        // NonRetryableFailure -> Result.failure() while preserving token
        run {
            val session = StoredDeviceSession("tok", "dev-1", "Pixel 8")
            val tokenStore = InMemoryTokenStore(session)
            val syncRepo = FakeSyncRepository().apply { nextOutcome = SyncOutcome.TlsError }
            val scheduler = RecordingScheduler()
            val coordinator = createCoordinator(tokenStore, syncRepo, scheduler = scheduler)
            val worker = TestListenableWorkerBuilder<SyncWorker>(context)
                .setWorkerFactory(testWorkerFactory(coordinator))
                .build()

            assertEquals(ListenableWorker.Result.failure(), worker.doWork())
            assertEquals(TokenReadResult.Present(session), tokenStore.readBlocking())
        }
    }

    @Test
    fun `SyncCoordinator respects 429 cooldown, outbox-before-pull rules, and coalesces concurrent callers`() = runTest {
        val dispatcher = StandardTestDispatcher(testScheduler)
        val clock = MutableClock(Instant.parse("2026-12-09T04:00:00Z"))
        val tokenStore = InMemoryTokenStore(initial = null)
        val syncRepo = FakeSyncRepository()
        val outboxRunner = FakeOutboxRetryRunner()
        val scheduler = RecordingScheduler()
        val sessionCoordinator = DeviceSessionCoordinator(tokenStore, dispatcher)
        val coordinator = SyncCoordinator(
            syncRepository = syncRepo,
            outboxRetryRunner = outboxRunner,
            sessionCoordinator = sessionCoordinator,
            syncWorkScheduler = scheduler,
            clock = clock,
            ioDispatcher = dispatcher,
        )

        // Signed out: onAppForegrounded does nothing at all
        coordinator.onAppForegrounded()
        assertEquals(0, scheduler.periodicCalls)
        assertEquals(0, outboxRunner.calls)
        assertEquals(0, syncRepo.calls)

        // Sign in and hit 429
        sessionCoordinator.saveSignedInSession(StoredDeviceSession("synthetic-coord-tok", "dev-1", "Pixel 8"))
        outboxRunner.nextOutcome = OutboxDrainOutcome.RouteNotConfigured
        syncRepo.nextOutcome = SyncOutcome.RateLimited(SyncThrottleReason.SyncBusy, 60L)
        coordinator.onSignedIn()
        assertEquals(1, scheduler.periodicCalls)
        assertEquals(1, outboxRunner.calls)
        assertEquals(1, syncRepo.calls) // RouteNotConfigured MUST still pull cache!
        assertEquals(SyncUiStatus.RateLimited(60L, SyncThrottleReason.SyncBusy), coordinator.syncUiStatus.value)
        assertEquals(listOf(60L to 1), scheduler.delayedRetries)

        // Advance clock by 15s: onAppForegrounded skips network, requestManualSync updates remaining seconds (45s)
        clock.current = clock.current.plusSeconds(15)
        coordinator.onAppForegrounded()
        assertEquals(1, syncRepo.calls)

        coordinator.requestManualSync()
        assertEquals(1, syncRepo.calls)
        assertEquals(SyncUiStatus.RateLimited(45L, SyncThrottleReason.SyncBusy), coordinator.syncUiStatus.value)

        // Advance past cooldown -> outbox TransientFailure still triggers cache pull, and Success clears cooldown
        clock.current = clock.current.plusSeconds(50)
        outboxRunner.nextOutcome = OutboxDrainOutcome.TransientFailure
        syncRepo.nextOutcome = SyncOutcome.Success
        coordinator.onAppForegrounded()
        assertEquals(2, syncRepo.calls)
        assertEquals(SyncUiStatus.Idle, coordinator.syncUiStatus.value)

        // Outbox Unauthorized stops before calling syncRepository.syncCache()
        outboxRunner.nextOutcome = OutboxDrainOutcome.Unauthorized
        coordinator.requestManualSync()
        assertEquals(2, syncRepo.calls)
        assertEquals(1, scheduler.cancelAllCalls)
    }

    @Test
    fun `SyncCoordinator coalesces overlapping foreground and manual sync calls into a single pass`() = runBlocking {
        val gate = CompletableDeferred<Unit>()
        val syncRepo = FakeSyncRepository().apply {
            this.gate = gate
            nextOutcome = SyncOutcome.Success
        }
        val outboxRunner = FakeOutboxRetryRunner()
        val scheduler = RecordingScheduler()
        val coordinator = createCoordinator(
            tokenStore = InMemoryTokenStore(StoredDeviceSession("synthetic-coal-tok", "dev-1", "Pixel 8")),
            syncRepository = syncRepo,
            outboxRunner = outboxRunner,
            scheduler = scheduler,
        )

        val fg = async(Dispatchers.IO) { coordinator.onAppForegrounded() }
        while (syncRepo.calls == 0) {
            Thread.sleep(5)
        }
        val manual = async(Dispatchers.IO) { coordinator.requestManualSync() }
        Thread.sleep(40)
        gate.complete(Unit)

        fg.await()
        manual.await()
        assertEquals(1, outboxRunner.calls)
        assertEquals(1, syncRepo.calls)
        assertEquals(1, scheduler.cancelRetryCalls)
    }

    @Test
    fun `signOut while sync pass is in flight and returns 429 skips retry scheduling, resets UI and returns SignedOut`() = runBlocking {
        val gate = CompletableDeferred<Unit>()
        val syncRepo = FakeSyncRepository().apply {
            this.gate = gate
            nextOutcome = SyncOutcome.RateLimited(SyncThrottleReason.SyncBusy, 60L)
        }
        val tokenStore = InMemoryTokenStore(StoredDeviceSession("synthetic-signout-race-tok", "dev-1", "Pixel 8"))
        val sessionCoordinator = DeviceSessionCoordinator(tokenStore, Dispatchers.IO)
        val scheduler = RecordingScheduler()
        val coordinator = SyncCoordinator(
            syncRepository = syncRepo,
            outboxRetryRunner = FakeOutboxRetryRunner(),
            sessionCoordinator = sessionCoordinator,
            syncWorkScheduler = scheduler,
            clock = Clock.fixed(Instant.parse("2026-12-09T04:00:00Z"), ZoneOffset.UTC),
            ioDispatcher = Dispatchers.IO,
        )

        val bgJob = async(Dispatchers.IO) { coordinator.runBackgroundSync(rateLimitRetryAttempt = 1) }
        while (syncRepo.calls == 0) {
            Thread.sleep(5)
        }

        // Sign out while in-flight sync is waiting on server 429.
        sessionCoordinator.clearTokenOnly()
        coordinator.onSignedOut()
        sessionCoordinator.markSignedOutByUser()
        assertEquals(1, scheduler.cancelAllCalls)

        gate.complete(Unit)
        assertEquals(BackgroundSyncOutcome.SignedOut, bgJob.await())
        assertTrue("No delayed retry may be scheduled after sign-out", scheduler.delayedRetries.isEmpty())
        assertEquals(SyncUiStatus.Idle, coordinator.syncUiStatus.value)

        // Confirm cooldown was cleared by signing in again and verifying immediate sync runs.
        sessionCoordinator.saveSignedInSession(StoredDeviceSession("synthetic-signout-race-tok-2", "dev-2", "Pixel 9"))
        syncRepo.gate = null
        syncRepo.nextOutcome = SyncOutcome.Success
        coordinator.onSignedIn()
        assertEquals(2, syncRepo.calls)
        assertEquals(SyncUiStatus.Idle, coordinator.syncUiStatus.value)
    }

    @Test
    fun `signOut while prior session pass is in flight followed by onSignedIn for Session 2 isolates Session 2 state`() = runBlocking {
        val session1Outcomes = listOf(
            SyncOutcome.RateLimited(SyncThrottleReason.SyncInFlight, 60L),
            SyncOutcome.NetworkError,
            SyncOutcome.SignedOut,
        )

        for (session1Outcome in session1Outcomes) {
            val session1Gate = CompletableDeferred<Unit>()
            val syncRepo = FakeSyncRepository().apply {
                gatesQueue.addLast(session1Gate)
                outcomesQueue.addLast(session1Outcome)
                outcomesQueue.addLast(SyncOutcome.Success)
            }
            val tokenStore = InMemoryTokenStore(StoredDeviceSession("tok-session-1", "dev-1", "Pixel 8"))
            val sessionCoordinator = DeviceSessionCoordinator(tokenStore, Dispatchers.IO)
            val scheduler = RecordingScheduler()
            val coordinator = SyncCoordinator(
                syncRepository = syncRepo,
                outboxRetryRunner = FakeOutboxRetryRunner(),
                sessionCoordinator = sessionCoordinator,
                syncWorkScheduler = scheduler,
                clock = Clock.fixed(Instant.parse("2026-12-09T04:00:00Z"), ZoneOffset.UTC),
                ioDispatcher = Dispatchers.IO,
            )

            val session1Job = async(Dispatchers.IO) { coordinator.onAppForegrounded() }
            while (syncRepo.calls == 0) {
                Thread.sleep(5)
            }

            // Sign out Session 1 and immediately sign in Session 2 while Session 1's HTTP call is still paused.
            sessionCoordinator.clearTokenOnly()
            coordinator.onSignedOut()
            sessionCoordinator.markSignedOutByUser()

            sessionCoordinator.saveSignedInSession(StoredDeviceSession("tok-session-2", "dev-2", "Pixel 9"))
            val session2Job = async(Dispatchers.IO) { coordinator.onSignedIn() }
            Thread.sleep(40)

            // Let Session 1 finish with session1Outcome; onSignedIn waits for Session 1's pass, then runs Session 2's pass.
            session1Gate.complete(Unit)

            session1Job.await()
            session2Job.await()

            assertEquals(2, syncRepo.calls)
            assertEquals(2, scheduler.periodicCalls)
            assertEquals(1, scheduler.cancelAllCalls)
            assertTrue("Session 1 $session1Outcome must never schedule delayed retry", scheduler.delayedRetries.isEmpty())
            assertEquals("Session 2 status must end Idle", SyncUiStatus.Idle, coordinator.syncUiStatus.value)
        }
    }

    @Test
    fun `foreground pass coalesced with running SyncWorker attempt 1 preserves retry attempt 1 on 429 and Success`() = runBlocking {
        // Case 1: 429 schedules nextAttempt = 2 (never 1) when foreground coalesces with attempt 1
        run {
            val gate = CompletableDeferred<Unit>()
            val syncRepo = FakeSyncRepository().apply {
                this.gate = gate
                nextOutcome = SyncOutcome.RateLimited(SyncThrottleReason.SyncBusy, 60L)
            }
            val scheduler = RecordingScheduler()
            val coordinator = createCoordinator(
                tokenStore = InMemoryTokenStore(StoredDeviceSession("synthetic-coal-429", "dev-1", "Pixel 8")),
                syncRepository = syncRepo,
                scheduler = scheduler,
            )

            val workerJob = async(Dispatchers.IO) { coordinator.runBackgroundSync(rateLimitRetryAttempt = 1) }
            while (syncRepo.calls == 0) {
                Thread.sleep(5)
            }
            val manualJob = async(Dispatchers.IO) { coordinator.requestManualSync() }
            Thread.sleep(40)
            gate.complete(Unit)

            assertEquals(BackgroundSyncOutcome.RateLimited(60L, 1), workerJob.await())
            manualJob.await()
            assertEquals(listOf(60L to 2), scheduler.delayedRetries)
        }

        // Case 2: Foreground starts first, worker attempt 1 joins -> Success calls cancelCompletedRetryCounterpart(1), not cancelRetryWork()
        run {
            val gate = CompletableDeferred<Unit>()
            val syncRepo = FakeSyncRepository().apply {
                this.gate = gate
                nextOutcome = SyncOutcome.Success
            }
            val scheduler = RecordingScheduler()
            val coordinator = createCoordinator(
                tokenStore = InMemoryTokenStore(StoredDeviceSession("synthetic-coal-ok", "dev-1", "Pixel 8")),
                syncRepository = syncRepo,
                scheduler = scheduler,
            )

            val fgJob = async(Dispatchers.IO) { coordinator.onAppForegrounded() }
            while (syncRepo.calls == 0) {
                Thread.sleep(5)
            }
            val workerJob = async(Dispatchers.IO) { coordinator.runBackgroundSync(rateLimitRetryAttempt = 1) }
            Thread.sleep(40)
            gate.complete(Unit)

            fgJob.await()
            assertEquals(BackgroundSyncOutcome.Success, workerJob.await())
            assertEquals(listOf(1), scheduler.cancelCounterpartCalls)
            assertEquals(0, scheduler.cancelRetryCalls)
        }
    }

    private fun createCoordinator(
        tokenStore: DeviceTokenStore,
        syncRepository: SyncRepository = FakeSyncRepository(),
        outboxRunner: OutboxRetryRunner = FakeOutboxRetryRunner(),
        scheduler: SyncWorkScheduler = RecordingScheduler(),
        clock: Clock = Clock.fixed(Instant.parse("2026-12-09T04:00:00Z"), ZoneOffset.UTC),
    ): SyncCoordinator = SyncCoordinator(
        syncRepository = syncRepository,
        outboxRetryRunner = outboxRunner,
        sessionCoordinator = DeviceSessionCoordinator(tokenStore, Dispatchers.IO),
        syncWorkScheduler = scheduler,
        clock = clock,
        ioDispatcher = Dispatchers.IO,
    )

    private fun testWorkerFactory(
        coordinator: SyncCoordinator,
    ): WorkerFactory = object : WorkerFactory() {
        override fun createWorker(
            appContext: Context,
            workerClassName: String,
            workerParameters: WorkerParameters,
        ): ListenableWorker? = when (workerClassName) {
            SyncWorker::class.java.name -> SyncWorker(appContext, workerParameters, coordinator)
            else -> null
        }
    }

    private fun awaitUniqueWorkFinished(wm: WorkManager, uniqueName: String): WorkInfo {
        val deadlineNanos = System.nanoTime() + TimeUnit.SECONDS.toNanos(5)
        while (System.nanoTime() < deadlineNanos) {
            val info = wm.getWorkInfosForUniqueWork(uniqueName).get().singleOrNull()
            if (info != null && info.state.isFinished) {
                return info
            }
            Thread.sleep(10)
        }
        error("Timed out waiting for $uniqueName to finish: ${wm.getWorkInfosForUniqueWork(uniqueName).get()}")
    }

    private fun awaitUniqueWorkEnqueued(wm: WorkManager, uniqueName: String): WorkInfo {
        val deadlineNanos = System.nanoTime() + TimeUnit.SECONDS.toNanos(5)
        while (System.nanoTime() < deadlineNanos) {
            val info = wm.getWorkInfosForUniqueWork(uniqueName).get().singleOrNull()
            if (info != null && info.state == WorkInfo.State.ENQUEUED) {
                return info
            }
            Thread.sleep(10)
        }
        error("Timed out waiting for $uniqueName to be enqueued: ${wm.getWorkInfosForUniqueWork(uniqueName).get()}")
    }

    private fun initializeTestWorkManager(workerFactory: WorkerFactory) {
        val config = Configuration.Builder()
            .setExecutor(SynchronousExecutor())
            .setTaskExecutor(SynchronousExecutor())
            .setWorkerFactory(workerFactory)
            .build()
        WorkManagerTestInitHelper.initializeTestWorkManager(context, config)
        initializedTestWorkManager = true
    }
}
