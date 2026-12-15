package au.com.callready.data.applications

import au.com.callready.data.local.entity.ApplicationEntity
import java.time.Instant
import kotlinx.coroutines.flow.Flow

/**
 * Strictly read-only repository over the local Room cache (CR-01, C-12).
 *
 * Applications are edited in the web app; only sync, sign-out and demo loading write cache tables.
 */
interface ApplicationRepository {
    fun observeAllApplications(): Flow<List<ApplicationEntity>>
    fun observeLastSyncedAt(): Flow<Instant?>
    fun observeApplicationDetail(applicationId: String): Flow<ApplicationDetail?>
}
