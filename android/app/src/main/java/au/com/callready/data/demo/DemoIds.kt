package au.com.callready.data.demo

/**
 * Ids of demo rows (C-12, "What does not change").
 *
 * Every demo id starts with [PREFIX]. A server id never holds a colon (the sync sends ids in the
 * hyphenated UUID form), so a demo id can never equal one. The rest of an application's id is its
 * key in `demo-set.json`. Contacts and numbers have no keys of their own there, so a contact's id
 * adds its position in the application's list, and a number's adds its position in the contact's,
 * each counted from 0 as the reader's messages count them (`contacts[0]`).
 *
 * The ids depend only on the file, so loading the same set twice gives the same ids.
 */
object DemoIds {

    const val PREFIX: String = "demo:"

    /** `demo:health-intern` */
    fun application(key: String): String = "$PREFIX$key"

    /** `demo:health-intern:0` */
    fun contact(applicationKey: String, contactIndex: Int): String = "${application(applicationKey)}:$contactIndex"

    /** `demo:health-intern:0:0` */
    fun phoneNumber(applicationKey: String, contactIndex: Int, numberIndex: Int): String =
        "${contact(applicationKey, contactIndex)}:$numberIndex"
}
