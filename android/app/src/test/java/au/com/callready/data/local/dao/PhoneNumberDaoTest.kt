package au.com.callready.data.local.dao

import android.database.sqlite.SQLiteConstraintException
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.data.local.entity.PhoneNumberEntity
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class PhoneNumberDaoTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val dao get() = db.database.phoneNumberDao()
    private lateinit var contactId: String

    @Before
    fun createContact() = runBlocking {
        val application = TestData.application().also { db.database.applicationDao().insert(it) }
        contactId = TestData.contact(application.id).also { db.database.contactDao().insert(it) }.id
    }

    @Test
    fun `a number with a label reads back identically`() = runTest {
        val original = PhoneNumberEntity(id = "number-labelled", contactId = contactId, e164 = TestData.MOBILE_1, label = "mobile")

        dao.insertAll(listOf(original))

        assertEquals(original, dao.getById(original.id))
    }

    @Test
    fun `a number without a label reads back with a null label`() = runTest {
        val number = PhoneNumberEntity(id = "number-unlabelled", contactId = contactId, e164 = TestData.LANDLINE_1)

        dao.insertAll(listOf(number))

        assertNull(dao.getById(number.id)!!.label)
    }

    @Test
    fun `getForContact lists the contact's numbers by id, not in the order they were added`() = runTest {
        // C-12: with server ids this order is arbitrary but stable. Added in the opposite order.
        dao.insertAll(
            listOf(
                TestData.phoneNumber(contactId, TestData.MOBILE_2, "mobile", id = "number-b"),
                TestData.phoneNumber(contactId, TestData.LANDLINE_2, "switchboard", id = "number-a"),
            ),
        )

        assertEquals(listOf("number-a", "number-b"), dao.getForContact(contactId).map { it.id })
        assertEquals(setOf(TestData.MOBILE_2, TestData.LANDLINE_2), dao.getForContact(contactId).map { it.e164 }.toSet())
    }

    @Test
    fun `the same number may be saved on two contacts`() = runTest {
        val application = TestData.application(roleTitle = "Demo Second Role").also { db.database.applicationDao().insert(it) }
        val otherContactId = TestData.contact(application.id).also { db.database.contactDao().insert(it) }.id

        dao.insertAll(listOf(TestData.phoneNumber(contactId, TestData.MOBILE_3), TestData.phoneNumber(otherContactId, TestData.MOBILE_3)))

        assertEquals(listOf(TestData.MOBILE_3), dao.getForContact(contactId).map { it.e164 })
        assertEquals(listOf(TestData.MOBILE_3), dao.getForContact(otherContactId).map { it.e164 })
    }

    @Test
    fun `upsertAll updates a cached number in place and adds a new one`() = runTest {
        val cached = TestData.phoneNumber(contactId, TestData.MOBILE_4, "mobile").also { dao.insertAll(listOf(it)) }
        val changed = cached.copy(label = "work mobile")
        val added = TestData.phoneNumber(contactId, TestData.LANDLINE_1, "office")

        dao.upsertAll(listOf(changed, added))

        assertEquals(changed, dao.getById(cached.id))
        assertEquals(added, dao.getById(added.id))
    }

    @Test
    fun `deleteById removes the targeted number only`() = runTest {
        val doomed = TestData.phoneNumber(contactId, TestData.MOBILE_4)
        val kept = TestData.phoneNumber(contactId, TestData.MOBILE_5)
        dao.insertAll(listOf(doomed, kept))

        assertEquals(1, dao.deleteById(doomed.id))

        assertNull(dao.getById(doomed.id))
        assertEquals(kept, dao.getById(kept.id))
    }

    @Test
    fun `syncedIds lists numbers under synced applications and never under demo ones`() = runTest {
        val synced = TestData.phoneNumber(contactId, TestData.MOBILE_1).also { dao.insertAll(listOf(it)) }
        val demoApplication = TestData.application(isDemo = true).also { db.database.applicationDao().insert(it) }
        val demoContact = TestData.contact(demoApplication.id).also { db.database.contactDao().insert(it) }
        dao.insertAll(listOf(TestData.phoneNumber(demoContact.id, TestData.MOBILE_2)))

        assertEquals(listOf(synced.id), dao.syncedIds())
    }

    @Test
    fun `a number for a contact that is not cached is rejected`() = runTest {
        val error = runCatching { dao.insertAll(listOf(TestData.phoneNumber(contactId = "contact-not-cached", e164 = TestData.MOBILE_5))) }
            .exceptionOrNull()

        assertTrue("expected a foreign key failure but got $error", error is SQLiteConstraintException)
    }
}
