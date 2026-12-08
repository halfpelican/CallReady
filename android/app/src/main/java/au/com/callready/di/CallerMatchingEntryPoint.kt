package au.com.callready.di

import au.com.callready.data.caller.CallerMatcher
import dagger.hilt.EntryPoint
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent

/**
 * Exists only for build-time binding validation. Dagger only checks bindings that something
 * requests, and nothing injects the matcher until the call-screening service (S5-3), so this
 * request makes the build fail if the matcher's graph (normaliser, libphonenumber, dispatcher,
 * DAOs, read transactions) is incomplete. CallerMatchingModuleTest also uses it to run the real
 * graph.
 *
 * Delete it once S5-3 injects the matcher, and move CallerMatchingModuleTest to that injection
 * site. Production code must use constructor or field injection, never this entry point.
 */
@EntryPoint
@InstallIn(SingletonComponent::class)
interface CallerMatchingEntryPoint {
    fun callerMatcher(): CallerMatcher
}
