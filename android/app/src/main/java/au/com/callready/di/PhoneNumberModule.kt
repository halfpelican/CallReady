package au.com.callready.di

import au.com.callready.data.phone.LibPhoneNumberNormaliser
import au.com.callready.data.phone.PhoneNumberNormaliser
import com.google.i18n.phonenumbers.PhoneNumberUtil
import dagger.Binds
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

/**
 * Phone-number graph: libphonenumber's [PhoneNumberUtil] and the [PhoneNumberNormaliser] used on
 * both save and lookup.
 *
 * App code gets [PhoneNumberUtil] only from here. If S4 measurements show the first call is slow
 * on the phone, this is where a faster `MetadataLoader` (libphonenumber FAQ) would be plugged in
 * with `PhoneNumberUtil.createInstance(loader)`.
 */
@Module
@InstallIn(SingletonComponent::class)
abstract class PhoneNumberModule {

    @Binds
    abstract fun bindPhoneNumberNormaliser(impl: LibPhoneNumberNormaliser): PhoneNumberNormaliser

    companion object {
        /**
         * Not called until something first uses it: the normaliser asks for it through
         * `dagger.Lazy`, on a background thread. Creating it loads the library classes;
         * region metadata loads on first parse.
         */
        @Provides
        @Singleton
        fun providePhoneNumberUtil(): PhoneNumberUtil = PhoneNumberUtil.getInstance()
    }
}
