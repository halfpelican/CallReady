package au.com.callready.data.sync

import android.content.Context
import androidx.hilt.work.HiltWorker
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import dagger.assisted.Assisted
import dagger.assisted.AssistedInject

/**
 * Background WorkManager worker for CallReady's periodic hourly sync and `429 Retry-After`
 * delayed retries (CR-06, C-26).
 *
 * All WorkManager scheduling/cancellation side effects are performed atomically inside
 * [SyncCoordinator] under its schedule lock before returning [BackgroundSyncOutcome].
 */
@HiltWorker
class SyncWorker @AssistedInject constructor(
    @Assisted appContext: Context,
    @Assisted workerParams: WorkerParameters,
    private val syncCoordinator: SyncCoordinator,
) : CoroutineWorker(appContext, workerParams) {

    override suspend fun doWork(): Result {
        val rateLimitAttempt = inputData.getInt(SyncWorkScheduler.KEY_RATE_LIMIT_RETRY_ATTEMPT, 0)
            .coerceAtLeast(0)

        return when (syncCoordinator.runBackgroundSync(rateLimitAttempt)) {
            BackgroundSyncOutcome.Success,
            BackgroundSyncOutcome.Unauthorized,
            BackgroundSyncOutcome.SignedOut,
            is BackgroundSyncOutcome.RateLimited,
            -> Result.success()
            BackgroundSyncOutcome.TransientFailure -> {
                if (runAttemptCount < SyncWorkScheduler.MAX_TRANSIENT_WORKER_RETRIES) {
                    Result.retry()
                } else {
                    Result.failure()
                }
            }
            BackgroundSyncOutcome.NonRetryableFailure -> Result.failure()
        }
    }
}
