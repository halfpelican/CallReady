package au.com.callready.data.sync

import android.content.Context
import androidx.work.Constraints
import androidx.work.Data
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import dagger.hilt.android.qualifiers.ApplicationContext
import java.util.concurrent.TimeUnit
import javax.inject.Inject
import javax.inject.Singleton

/** Schedules and cancels CallReady's periodic and rate-limit retry WorkManager jobs (C-26). */
interface SyncWorkScheduler {
    fun schedulePeriodicSync()
    fun scheduleDelayedRetry(delaySeconds: Long, nextAttempt: Int)
    fun cancelRetryWork()
    fun cancelCompletedRetryCounterpart(activeAttempt: Int)
    fun cancelAll()

    companion object {
        const val PERIODIC_SYNC_WORK_NAME = "callready_periodic_sync"
        const val RETRY_SYNC_WORK_NAME = "callready_sync_retry"
        const val RETRY_SYNC_ALT_WORK_NAME = "callready_sync_retry_next"
        const val PERIODIC_SYNC_INTERVAL_HOURS = 1L
        const val MAX_RATE_LIMIT_RETRY_ATTEMPTS = 5
        const val MAX_TRANSIENT_WORKER_RETRIES = 3
        const val KEY_RATE_LIMIT_RETRY_ATTEMPT = "rate_limit_retry_attempt"
    }
}

/**
 * [SyncWorkScheduler] backed by [WorkManager].
 *
 * Calls [WorkManager.getInstance] lazily inside each method (never in constructor/init) so
 * [au.com.callready.CallReadyApplication.onCreate] and incoming-call screening never trigger
 * WorkManager initialization when no sync is requested (C-26).
 */
@Singleton
class WorkManagerSyncScheduler @Inject constructor(
    @param:ApplicationContext private val context: Context,
) : SyncWorkScheduler {

    private fun workManager(): WorkManager = WorkManager.getInstance(context)

    override fun schedulePeriodicSync() {
        val request = PeriodicWorkRequestBuilder<SyncWorker>(
            SyncWorkScheduler.PERIODIC_SYNC_INTERVAL_HOURS,
            TimeUnit.HOURS,
        )
            .setConstraints(connectedConstraints())
            .build()
        workManager().enqueueUniquePeriodicWork(
            SyncWorkScheduler.PERIODIC_SYNC_WORK_NAME,
            ExistingPeriodicWorkPolicy.KEEP,
            request,
        )
    }

    override fun scheduleDelayedRetry(delaySeconds: Long, nextAttempt: Int) {
        if (nextAttempt < 1 || nextAttempt > SyncWorkScheduler.MAX_RATE_LIMIT_RETRY_ATTEMPTS) {
            return
        }
        val wm = workManager()
        val targetWorkName = if (nextAttempt == 1) {
            // Triggered from foreground or periodic work; clear any stale alternate retry slot.
            wm.cancelUniqueWork(SyncWorkScheduler.RETRY_SYNC_ALT_WORK_NAME)
            SyncWorkScheduler.RETRY_SYNC_WORK_NAME
        } else if (nextAttempt % 2 == 0) {
            // Even attempts enqueue onto ALT so an odd running worker never cancels itself (C-26 4b).
            SyncWorkScheduler.RETRY_SYNC_ALT_WORK_NAME
        } else {
            // Odd attempts enqueue onto RETRY so an even running worker never cancels itself (C-26 4b).
            SyncWorkScheduler.RETRY_SYNC_WORK_NAME
        }

        val inputData = Data.Builder()
            .putInt(SyncWorkScheduler.KEY_RATE_LIMIT_RETRY_ATTEMPT, nextAttempt)
            .build()

        val request = OneTimeWorkRequestBuilder<SyncWorker>()
            .setInitialDelay(delaySeconds.coerceAtLeast(1L), TimeUnit.SECONDS)
            .setConstraints(connectedConstraints())
            .setInputData(inputData)
            .build()

        wm.enqueueUniqueWork(
            targetWorkName,
            ExistingWorkPolicy.REPLACE,
            request,
        )
    }

    override fun cancelRetryWork() {
        val wm = workManager()
        wm.cancelUniqueWork(SyncWorkScheduler.RETRY_SYNC_WORK_NAME)
        wm.cancelUniqueWork(SyncWorkScheduler.RETRY_SYNC_ALT_WORK_NAME)
    }

    override fun cancelCompletedRetryCounterpart(activeAttempt: Int) {
        if (activeAttempt <= 0) {
            cancelRetryWork()
            return
        }
        // Only cancel the alternate slot so the currently finishing retry worker completes as SUCCEEDED.
        val counterpart = if (activeAttempt % 2 == 1) {
            SyncWorkScheduler.RETRY_SYNC_ALT_WORK_NAME
        } else {
            SyncWorkScheduler.RETRY_SYNC_WORK_NAME
        }
        workManager().cancelUniqueWork(counterpart)
    }

    override fun cancelAll() {
        val wm = workManager()
        wm.cancelUniqueWork(SyncWorkScheduler.PERIODIC_SYNC_WORK_NAME)
        wm.cancelUniqueWork(SyncWorkScheduler.RETRY_SYNC_WORK_NAME)
        wm.cancelUniqueWork(SyncWorkScheduler.RETRY_SYNC_ALT_WORK_NAME)
    }

    private fun connectedConstraints(): Constraints =
        Constraints.Builder()
            .setRequiredNetworkType(NetworkType.CONNECTED)
            .build()
}
