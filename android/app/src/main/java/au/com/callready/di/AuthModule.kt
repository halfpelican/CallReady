package au.com.callready.di

import au.com.callready.data.auth.AndroidKeystoreTokenCipher
import au.com.callready.data.auth.DeviceSessionCoordinator
import au.com.callready.data.auth.DeviceTokenStore
import au.com.callready.data.auth.FileDeviceTokenStore
import au.com.callready.data.auth.TokenCipher
import au.com.callready.data.remote.TokenCredentialsProvider
import au.com.callready.data.remote.UnauthorizedTokenHandler
import au.com.callready.ui.auth.DefaultDeviceNameProvider
import au.com.callready.ui.auth.DeviceNameProvider
import dagger.Binds
import dagger.Module
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent

/** Hilt bindings for encrypted device token storage, session coordination and device naming. */
@Module
@InstallIn(SingletonComponent::class)
abstract class AuthModule {

    @Binds
    abstract fun bindTokenCipher(impl: AndroidKeystoreTokenCipher): TokenCipher

    @Binds
    abstract fun bindDeviceTokenStore(impl: FileDeviceTokenStore): DeviceTokenStore

    @Binds
    abstract fun bindTokenCredentialsProvider(impl: DeviceSessionCoordinator): TokenCredentialsProvider

    @Binds
    abstract fun bindUnauthorizedTokenHandler(impl: DeviceSessionCoordinator): UnauthorizedTokenHandler

    @Binds
    abstract fun bindDeviceNameProvider(impl: DefaultDeviceNameProvider): DeviceNameProvider
}
