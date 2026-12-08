package au.com.callready.data.local.dao

import android.database.sqlite.SQLiteConstraintException
import androidx.test.ext.junit.runners.AndroidJUnit4
import app.cash.turbine.test
import au.com.callready.data.local.entity.ContactEntity
import au.com.callready.testing.InMemoryDatabaseRule
import au.com.callready.testing.TestData
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class ContactDaoTest {

    @get:Rule
    val db = InMemoryDatabaseRule()

    private val applicationDao get() = db.database.applicationDao()
    private val contactDao get() = db.database.contactDao()
    private val phoneNumberDao get() = db.database.phoneNumberDao()

    private suspend fun newApplication(isDemo: Boolean = false): String =
        TestData.application(isDemo = isDemo).also { applicationDao.insert(it) }.id

    @Test
    fun `a contact with every field set reads back identically`() = runTest {
        val original = ContactEntity(
            id = "contact-every-field",
            applicationId = newApplication(),
            name = "Demo Recruiter",
            organisation = "Example Recruitment Pty Ltd",
            role = "Talent Acquisition Partner",
            email = "demo.recruiter@example.com",
        )

        contactDao.insert(original)

        assertEquals(original, contactDao.getById(original.id))
    }

    @Test
    fun `a contact with only a name reads back with null optional fields`() = runTest {
        val contact = ContactEntity(id = "contact-name-only", applicationId = newApplication(), name = "Talent team")

        contactDao.insert(contact)
        val readBack = contactDao.getById(contact.id)!!

        assertNull(readBack.organisation)
        assertNull(readBack.role)
        assertNull(readBack.email)
    }

    @Test
    fun `a contact for an application that is not cached is rejected, by insert and by upsert`() = runTest {
        val orphan = TestData.contact(applicationId = "application-not-cached")

        val inserted = runCatching { contactDao.insert(orphan) }.exceptionOrNull()
        val upserted = runCatching { contactDao.upsertAll(listOf(orphan)) }.exceptionOrNull()

        assertTrue("expected a foreign key failure but got $inserted", inserted is SQLiteConstraintException)
        assertTrue(inserted!!.message.orEmpty().contains("FOREIGN KEY", ignoreCase = true))
        assertTrue("expected a foreign key failure but got $upserted", upserted is SQLiteConstraintException)
    }

    @Test
    fun `upsertAll updates a cached contact in place, so its numbers stay`() = runTest {
        val applicationId = newApplication()
        val contact = TestData.contact(applicationId).also { contactDao.insert(it) }
        val number = TestData.phoneNumber(contact.id).also { phoneNumberDao.insertAll(listOf(it)) }
        val changed = contact.copy(email = "demo.updated@example.com")
        val added = TestData.contact(applicationId, name = "Demo Hiring Manager")

        contactDao.upsertAll(listOf(changed, added))

        assertEquals(changed, contactDao.getById(contact.id))
        assertEquals(added, contactDao.getById(added.id))
        assertEquals(number, phoneNumberDao.getById(number.id))
    }

    @Test
    fun `deleteById deletes the contact and its phone numbers but not the application or other contacts`() = runTest {
        val applicationId = newApplication()
        val doomed = TestData.contact(applicationId, name = "Demo Recruiter").also { contactDao.insert(it) }
        val kept = TestData.contact(applicationId, name = "Demo Hiring Manager").also { contactDao.insert(it) }
        val doomedNumber = TestData.phoneNumber(doomed.id, TestData.MOBILE_1)
        val keptNumber = TestData.phoneNumber(kept.id, TestData.MOBILE_2)
        phoneNumberDao.insertAll(listOf(doomedNumber, keptNumber))

        assertEquals(1, contactDao.deleteById(doomed.id))

        assertNull(contactDao.getById(doomed.id))
        assertNull(phoneNumberDao.getById(doomedNumber.id))
        assertNotNull(contactDao.getById(kept.id))
        assertNotNull(phoneNumberDao.getById(keptNumber.id))
        assertNotNull(applicationDao.getById(applicationId))
    }

    @Test
    fun `syncedIds lists contacts of synced applications and never of demo ones`() = runTest {
        val synced = TestData.contact(newApplication()).also { contactDao.insert(it) }
        TestData.contact(newApplication(isDemo = true)).also { contactDao.insert(it) }

        assertEquals(listOf(synced.id), contactDao.syncedIds())
    }

    @Test
    fun `contacts of an application come with their own phone numbers only, sorted by name`() = runTest {
        val applicationId = newApplication()
        val otherApplicationId = newApplication()
        // Ids run against the name order.
        val zed = TestData.contact(applicationId, name = "zed Demo", id = "contact-a").also { contactDao.insert(it) }
        val amy = TestData.contact(applicationId, name = "Amy Demo", id = "contact-z").also { contactDao.insert(it) }
        contactDao.insert(TestData.contact(otherApplicationId, name = "Other Demo"))
        phoneNumberDao.insertAll(
            listOf(
                TestData.phoneNumber(zed.id, TestData.MOBILE_1, label = "mobile"),
                TestData.phoneNumber(zed.id, TestData.LANDLINE_1, label = "office"),
                TestData.phoneNumber(amy.id, TestData.MOBILE_2),
            ),
        )

        val result = contactDao.observeWithPhoneNumbersForApplication(applicationId).first()

        // Case-insensitive name order: "Amy" before "zed".
        assertEquals(listOf(amy.id, zed.id), result.map { it.contact.id })
        assertEquals(setOf(TestData.MOBILE_2), result[0].phoneNumbers.map { it.e164 }.toSet())
        assertEquals(setOf(TestData.MOBILE_1, TestData.LANDLINE_1), result[1].phoneNumbers.map { it.e164 }.toSet())
    }

    @Test
    fun `contacts with phone numbers re-emit when a phone number is added`() = runTest {
        val contact = TestData.contact(newApplication()).also { contactDao.insert(it) }

        contactDao.observeWithPhoneNumbersForApplication(contact.applicationId).test {
            assertEquals(emptyList<String>(), awaitItem().single().phoneNumbers.map { it.e164 })

            phoneNumberDao.insertAll(listOf(TestData.phoneNumber(contact.id, TestData.MOBILE_3)))

            assertEquals(listOf(TestData.MOBILE_3), awaitItem().single().phoneNumbers.map { it.e164 })
            cancelAndIgnoreRemainingEvents()
        }
    }
}
