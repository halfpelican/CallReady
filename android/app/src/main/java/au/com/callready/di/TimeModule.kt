package au.com.callready.di

import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import java.time.Clock

/**
 * The clock that code reading "now" or "today" uses, injected so tests can fix the date. First
 * user: the demo loader, which resolves the demo set's relative dates against today.
 */
@Module
@InstallIn(SingletonComponent::class)
object TimeModule {

    /** The device clock in the device's current time zone. */
    @Provides
    fun provideClock(): Clock = Clock.systemDefaultZone()
}
