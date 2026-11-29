package au.com.callready.testing

import au.com.callready.data.phone.LibPhoneNumberNormaliser
import com.google.i18n.phonenumbers.PhoneNumberUtil

/**
 * The production normaliser over the real libphonenumber, built without Hilt. Plain JVM: no
 * Context and no Robolectric needed.
 */
fun libPhoneNumberNormaliser(): LibPhoneNumberNormaliser =
    LibPhoneNumberNormaliser(dagger.Lazy { PhoneNumberUtil.getInstance() })
