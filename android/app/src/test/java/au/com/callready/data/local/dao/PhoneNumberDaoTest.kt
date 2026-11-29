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
    private var contactId = 0L

    @Before
    fun createContact() = runBlocking {
        val applicationId = db.database.applicationDao().insert(TestData.application())
        contactId = db.database.contactDao().insert(TestData.contact(applicationId))
    }

    @Test
    fun `a number with a label reads back identically`() = runTest {
        val original = PhoneNumberEntity(contactId = contactId, e164 = TestData.MOBILE_1, label = "mobile")

        val id = dao.insert(original)

        assertEquals(original.copy(id = id), dao.getById(id))
    }

    @Test
    fun `a number without a label reads back with a null label`() = runTest {
        val id = dao.insert(PhoneNumberEntity(contactId = contactId, e164 = TestData.LANDLINE_1))

        assertNull(dao.getById(id)!!.label)
    }

    @Test
    fun `insertAll stores every number for the contact in insertion order`() = runTest {
        val ids = dao.insertAll(
            listOf(
                TestData.phoneNumber(contactId, TestData.MOBILE_2, "mobile"),
                TestData.phoneNumber(contactId, TestData.LANDLINE_2, "switchboard"),
            ),
        )

        assertEquals(2, ids.size)
        assertEquals(listOf(TestData.MOBILE_2, TestData.LANDLINE_2), dao.getForContact(contactId).map { it.e164 })
    }

    @Test
    fun `the same number may be saved on two contacts`() = runTest {
        val applicationId = db.database.applicationDao().insert(TestData.application(roleTitle = "Demo Second Role"))
        val otherContactId = db.database.contactDao().insert(TestData.contact(applicationId))

        dao.insert(TestData.phoneNumber(contactId, TestData.MOBILE_3))
        dao.insert(TestData.phoneNumber(otherContactId, TestData.MOBILE_3))

        assertEquals(listOf(TestData.MOBILE_3), dao.getForContact(contactId).map { it.e164 })
        assertEquals(listOf(TestData.MOBILE_3), dao.getForContact(otherContactId).map { it.e164 })
    }

    @Test
    fun `update and delete affect the targeted number`() = runTest {
        val id = dao.insert(TestData.phoneNumber(contactId, TestData.MOBILE_4, "mobile"))
        val updated = dao.getById(id)!!.copy(label = "work mobile")

        assertEquals(1, dao.update(updated))
        assertEquals(updated, dao.getById(id))

        assertEquals(1, dao.delete(updated))
        assertNull(dao.getById(id))
    }

    @Test
    fun `a number for a contact that does not exist is rejected`() = runTest {
        val error = runCatching { dao.insert(TestData.phoneNumber(contactId = 999, e164 = TestData.MOBILE_5)) }
            .exceptionOrNull()

        assertTrue("expected a foreign key failure but got $error", error is SQLiteConstraintException)
    }
}
