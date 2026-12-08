package au.com.callready.data.caller

import android.util.Log
import au.com.callready.data.local.ReadTransactionRunner
import au.com.callready.data.local.dao.ApplicationDao
import au.com.callready.data.local.dao.ContactDao
import au.com.callready.data.phone.PhoneNumberNormaliser
import au.com.callready.di.IoDispatcher
import javax.inject.Inject
import kotlin.coroutines.cancellation.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.withContext

/**
 * [CallerMatcher] backed by the local Room cache. No network. At most two queries, in this order:
 *
 * 1. [ContactDao.findByE164], only when the number normalises. Its first row is the answer
 *    (the query already orders live applications first, then the most recent).
 * 2. [ApplicationDao.countLive], only when no saved contact matched. A withheld or unreadable
 *    number skips step 1 and comes straight here, because SPEC section 6 says withheld numbers
 *    must not be skipped while applications are live.
 *
 * Both steps run inside one read transaction ([ReadTransactionRunner]), so a sync that commits
 * while a call is being matched is seen wholly or not at all (C-12, "The cache"). Without it, a
 * number that the sync saved on a non-live application, in the same commit that ended every live
 * one, could be missed by step 1 and then counted by step 2 against the new state: no alert,
 * though either state alone gives one.
 *
 * Threads: normalising runs on [ioDispatcher] (Dispatchers.IO in the app), because libphonenumber
 * must not run on the main thread and its first use reads metadata from the APK. The two queries
 * run in Room's read transaction, which Room confines to one thread taken from its query
 * dispatcher, Dispatchers.IO by default. RoomReadTransactionRunner says when that transaction can
 * wait for a sync: on a write-ahead-logging database, the usual case, it does not.
 *
 * Failure, step by step:
 * - If normalising fails, the number is treated as unreadable and step 2 still runs.
 * - If step 1 fails (the query, or mapping a row), it is treated like "no saved contact" and step
 *   2 still runs. One unreadable row must not silence every call whose lookup reaches it.
 * - Only a failure of step 2 itself gives [CallerMatch.Silent].
 * - The transaction itself (C-12 left this to S4-1): if it cannot be begun, no step has run, so
 *   both steps run once more without it, with the same handling: a rare mixed read is better than
 *   a certain silence. If it fails only when ending, after both steps ran, their answer stands:
 *   the reads were made inside the transaction.
 * So [match] never throws, and still runs at most two queries. Each failure is logged by exception
 * class name only (see [logFailure]). The screening service will already have allowed the call, so
 * the worst case is a missed or late notification, never a blocked or delayed call.
 */
class LocalCallerMatcher @Inject constructor(
    private val normaliser: PhoneNumberNormaliser,
    private val contactDao: ContactDao,
    private val applicationDao: ApplicationDao,
    private val readTransaction: ReadTransactionRunner,
    @param:IoDispatcher private val ioDispatcher: CoroutineDispatcher,
) : CallerMatcher {

    override suspend fun match(rawNumber: String?): CallerMatch = withContext(ioDispatcher) {
        val e164 = normalise(rawNumber)
        var answer: CallerMatch? = null
        try {
            readTransaction.inReadTransaction { answer = lookUp(e164) }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            logFailure("Read transaction failed; the lookup's answer stands or runs without it", e)
        }
        answer ?: lookUp(e164)
    }

    /** The normalised number, or null when it is withheld, unreadable, or normalising failed. */
    private fun normalise(rawNumber: String?): String? = try {
        normaliser.normalise(rawNumber)
    } catch (e: Exception) {
        logFailure("Number could not be read; checking live applications instead", e)
        null
    }

    /** Steps 1 and 2. Throws nothing but cancellation. */
    private suspend fun lookUp(e164: String?): CallerMatch {
        // Step 1: saved contact.
        if (e164 != null) {
            try {
                val best = contactDao.findByE164(e164).firstOrNull()
                if (best != null) {
                    return CallerMatch.SavedContact(contact = best.contact, application = best.application, e164 = e164)
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                logFailure("Contact lookup failed; checking live applications instead", e)
            }
        }

        // Step 2: live count.
        return try {
            val liveCount = applicationDao.countLive()
            if (liveCount > 0) CallerMatch.PossibleRecruiter(liveCount, e164) else CallerMatch.Silent
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            logFailure("Live application count failed; no alert for this call", e)
            CallerMatch.Silent
        }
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
