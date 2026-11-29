package au.com.callready.data.demo

/**
 * The bundled demo set is broken: a file is missing, unreadable or malformed, or a value is invalid
 * (unknown key, unknown status, a phone number that does not normalise, a prep card over its
 * limits, and so on). The message names the file and the record.
 *
 * Thrown before anything is written, so a broken set never changes the database. The demo files
 * are built into the app, so this is a build defect that the unit tests are there to catch, not a
 * condition the app is expected to recover from.
 */
class DemoDataException(message: String, cause: Throwable? = null) : Exception(message, cause)
