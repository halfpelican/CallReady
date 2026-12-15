package au.com.callready.data.applications

import au.com.callready.data.local.dao.ApplicationDao
import au.com.callready.data.local.dao.ContactDao
import au.com.callready.data.local.dao.LinkedDocumentDao
import au.com.callready.data.local.dao.LinkedMeetingDao
import au.com.callready.data.local.dao.SyncStateDao
import au.com.callready.data.local.entity.ApplicationEntity
import java.time.Instant
import javax.inject.Inject
import javax.inject.Singleton
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.flow.map

/**
 * Room-backed read-only [ApplicationRepository] (CR-01, C-12).
 */
@Singleton
class RoomApplicationRepository @Inject constructor(
    private val applicationDao: ApplicationDao,
    private val contactDao: ContactDao,
    private val linkedDocumentDao: LinkedDocumentDao,
    private val linkedMeetingDao: LinkedMeetingDao,
    private val syncStateDao: SyncStateDao,
) : ApplicationRepository {

    override fun observeAllApplications(): Flow<List<ApplicationEntity>> =
        applicationDao.observeAll()

    override fun observeLastSyncedAt(): Flow<Instant?> =
        syncStateDao.observe().map { it?.lastSucceededAt }

    @OptIn(ExperimentalCoroutinesApi::class)
    override fun observeApplicationDetail(applicationId: String): Flow<ApplicationDetail?> =
        applicationDao.observeById(applicationId).flatMapLatest { application ->
            if (application == null) {
                flowOf(null)
            } else {
                combine(
                    contactDao.observeWithPhoneNumbersForApplication(applicationId),
                    linkedDocumentDao.observeForApplication(applicationId),
                    linkedMeetingDao.observeForApplication(applicationId),
                ) { contacts, linkedDocuments, linkedMeetings ->
                    ApplicationDetail(
                        application = application,
                        contacts = contacts,
                        linkedDocuments = linkedDocuments,
                        linkedMeetings = linkedMeetings,
                    )
                }
            }
        }
}
