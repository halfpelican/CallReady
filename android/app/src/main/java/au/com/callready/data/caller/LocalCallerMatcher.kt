package au.com.callready.data.caller

import android.util.Log
import au.com.callready.data.local.dao.ApplicationDao
import au.com.callready.data.local.dao.ContactDao
import au.com.callready.data.phone.PhoneNumberNormaliser
import au.com.callready.di.IoDispatcher
import javax.inject.Inject
import kotlin.coroutines.cancellation.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.withContext

/**
 * [CallerMatcher] backed by the local Room database. At most two queries, in this order:
 *
 * 1. [ContactDao.findByE164], only when the number normalises. Its first row is the answer
 *    (the query already orders live applications first, then the most recent).
 * 2. [ApplicationDao.countLive], only when no saved contact matched. A withheld or unreadable
 *    number skips step 1 and comes straight here, because SPEC section 5 says withheld numbers
 *    must not be skipped while applications are live.
 *
 * Everything, including libphonenumber, runs on [ioDispatcher] (Dispatchers.IO in the app):
 * libphonenumber must not run on the main thread, and its first use reads metadata from the APK.
 *
 * Failure, step by step:
 * - If step 1 fails (normalising, the query, or mapping a row, for example a stored status this
 *   app version does not recognise), it is treated like "no saved contact" and step 2 still runs.
 *   One unreadable row must not silence every call whose lookup reaches it, and an unreadable
 *   number already goes to step 2 anyway.
 * - Only a failure of step 2 itself gives [CallerMatch.Silent].
 * Each failure is logged by exception class name only (see [logFailure]). The service will already
 * have allowed the call, so the worst case is a missed notification, never a blocked or delayed call.
 */
class LocalCallerMatcher @Inject constructor(
    private val normaliser: PhoneNumberNormaliser,
    private val contactDao: ContactDao,
    private val applicationDao: ApplicationDao,
    @param:IoDispatcher private val ioDispatcher: CoroutineDispatcher,
) : CallerMatcher {

    override suspend fun match(rawNumber: String?): CallerMatch = withContext(ioDispatcher) {
        // Step 1: saved contact. Kept if normalising worked, so step 2 can still report it.
        var e164: String? = null
        try {
            e164 = normaliser.normalise(rawNumber)
            val saved = e164?.let { findSavedContact(it) }
            if (saved != null) return@withContext saved
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            logFailure("Contact lookup failed; checking live applications instead", e)
        }

        // Step 2: live count.
        try {
            val liveCount = applicationDao.countLive()
            if (liveCount > 0) CallerMatch.PossibleRecruiter(liveCount, e164) else CallerMatch.Silent
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            logFailure("Live application count failed; no alert for this call", e)
            CallerMatch.Silent
        }
    }

    private suspend fun findSavedContact(e164: String): CallerMatch.SavedContact? =
        contactDao.findByE164(e164).firstOrNull()?.let { best ->
            CallerMatch.SavedContact(contact = best.contact, application = best.application, e164 = e164)
        }

    /**
     * Logs the exception's class name only. Its message, cause chain and stack trace are left out
     * on purpose: any of them could contain the caller's number or a contact's details.
     */
    private fun logFailure(what: String, e: Exception) {
        Log.e(TAG, "$what (${e.javaClass.name})")
    }

    private companion object {
        const val TAG = "CallerMatcher"
    }
}
