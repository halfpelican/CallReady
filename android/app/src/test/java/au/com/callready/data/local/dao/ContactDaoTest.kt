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

    @Test
    fun `a contact with every field set reads back identically`() = runTest {
        val applicationId = applicationDao.insert(TestData.application())
        val original = ContactEntity(
            applicationId = applicationId,
            name = "Demo Recruiter",
            organisation = "Example Recruitment Pty Ltd",
            role = "Talent Acquisition Partner",
            email = "demo.recruiter@example.com",
        )

        val id = contactDao.insert(original)

        assertEquals(original.copy(id = id), contactDao.getById(id))
    }

    @Test
    fun `a contact with only a name reads back with null optional fields`() = runTest {
        val applicationId = applicationDao.insert(TestData.application())

        val id = contactDao.insert(ContactEntity(applicationId = applicationId, name = "Talent team"))
        val readBack = contactDao.getById(id)!!

        assertNull(readBack.organisation)
        assertNull(readBack.role)
        assertNull(readBack.email)
    }

    @Test
    fun `a contact for an application that does not exist is rejected`() = runTest {
        val error = runCatching { contactDao.insert(TestData.contact(applicationId = 999)) }.exceptionOrNull()

        assertTrue("expected a foreign key failure but got $error", error is SQLiteConstraintException)
        assertTrue(error!!.message.orEmpty().contains("FOREIGN KEY", ignoreCase = true))
    }

    @Test
    fun `update changes the contact`() = runTest {
        val applicationId = applicationDao.insert(TestData.application())
        val id = contactDao.insert(TestData.contact(applicationId))
        val updated = contactDao.getById(id)!!.copy(email = "demo.updated@example.com")

        assertEquals(1, contactDao.update(updated))
        assertEquals(updated, contactDao.getById(id))
    }

    @Test
    fun `deleting a contact deletes its phone numbers but not the application or other contacts`() = runTest {
        val applicationId = applicationDao.insert(TestData.application())
        val doomed = contactDao.insert(TestData.contact(applicationId, name = "Demo Recruiter"))
        val kept = contactDao.insert(TestData.contact(applicationId, name = "Demo Hiring Manager"))
        val doomedNumber = phoneNumberDao.insert(TestData.phoneNumber(doomed, TestData.MOBILE_1))
        val keptNumber = phoneNumberDao.insert(TestData.phoneNumber(kept, TestData.MOBILE_2))

        contactDao.delete(contactDao.getById(doomed)!!)

        assertNull(contactDao.getById(doomed))
        assertNull(phoneNumberDao.getById(doomedNumber))
        assertNotNull(contactDao.getById(kept))
        assertNotNull(phoneNumberDao.getById(keptNumber))
        assertNotNull(applicationDao.getById(applicationId))
    }

    @Test
    fun `contacts of an application come with their own phone numbers only, sorted by name`() = runTest {
        val applicationId = applicationDao.insert(TestData.application())
        val otherApplicationId = applicationDao.insert(TestData.application(roleTitle = "Demo Other Role"))
        val zed = contactDao.insert(TestData.contact(applicationId, name = "zed Demo"))
        val amy = contactDao.insert(TestData.contact(applicationId, name = "Amy Demo"))
        contactDao.insert(TestData.contact(otherApplicationId, name = "Other Demo"))
        phoneNumberDao.insert(TestData.phoneNumber(zed, TestData.MOBILE_1, label = "mobile"))
        phoneNumberDao.insert(TestData.phoneNumber(zed, TestData.LANDLINE_1, label = "office"))
        phoneNumberDao.insert(TestData.phoneNumber(amy, TestData.MOBILE_2))

        val result = contactDao.observeWithPhoneNumbersForApplication(applicationId).first()

        // Case-insensitive name order: "Amy" before "zed".
        assertEquals(listOf(amy, zed), result.map { it.contact.id })
        assertEquals(setOf(TestData.MOBILE_2), result[0].phoneNumbers.map { it.e164 }.toSet())
        assertEquals(setOf(TestData.MOBILE_1, TestData.LANDLINE_1), result[1].phoneNumbers.map { it.e164 }.toSet())
    }

    @Test
    fun `contacts with phone numbers re-emit when a phone number is added`() = runTest {
        val applicationId = applicationDao.insert(TestData.application())
        val contactId = contactDao.insert(TestData.contact(applicationId))

        contactDao.observeWithPhoneNumbersForApplication(applicationId).test {
            assertEquals(emptyList<String>(), awaitItem().single().phoneNumbers.map { it.e164 })

            phoneNumberDao.insert(TestData.phoneNumber(contactId, TestData.MOBILE_3))

            assertEquals(listOf(TestData.MOBILE_3), awaitItem().single().phoneNumbers.map { it.e164 })
            cancelAndIgnoreRemainingEvents()
        }
    }
}
