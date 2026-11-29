package au.com.callready.di

import au.com.callready.data.demo.DemoDataRepository
import dagger.hilt.EntryPoint
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent

/**
 * Exists only for build-time binding validation, like [CallerMatchingEntryPoint]. Dagger only
 * checks bindings that something requests, and nothing injects the demo repository until the
 * demo-mode switch (S3-5), so this request makes the build fail if its graph (database, asset
 * source, normaliser, clock, dispatcher) is incomplete. DemoDataModuleTest also uses it to run the
 * real graph.
 *
 * Delete it once S3-5 injects the repository, and move DemoDataModuleTest to that injection site.
 * Production code must use constructor or field injection, never this entry point.
 */
@EntryPoint
@InstallIn(SingletonComponent::class)
interface DemoDataEntryPoint {
    fun demoDataRepository(): DemoDataRepository
}
