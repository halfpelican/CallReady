package au.com.callready

import android.app.Activity
import android.app.Application
import android.os.Bundle
import android.util.Log
import androidx.hilt.work.HiltWorkerFactory
import androidx.work.Configuration
import au.com.callready.data.sync.SyncCoordinator
import au.com.callready.di.ApplicationScope
import dagger.hilt.android.HiltAndroidApp
import javax.inject.Inject
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

/**
 * Application entry point. [HiltAndroidApp] makes Hilt generate the app-wide
 * (singleton) dependency container and attach it to this Application.
 *
 * Implements [Configuration.Provider] with selective `WorkManagerInitializer` removal so
 * WorkManager initializes lazily on first [androidx.work.WorkManager.getInstance] call (never
 * during [onCreate] or incoming-call screening, C-26).
 */
@HiltAndroidApp
class CallReadyApplication : Application(), Configuration.Provider {

    @Inject
    lateinit var workerFactory: HiltWorkerFactory

    @Inject
    lateinit var syncCoordinator: dagger.Lazy<SyncCoordinator>

    @Inject
    @ApplicationScope
    lateinit var applicationScope: CoroutineScope

    override val workManagerConfiguration: Configuration
        get() = Configuration.Builder()
            .setWorkerFactory(workerFactory)
            .build()

    private var startedActivityCount = 0
    private var restartingForConfigurationChange = false

    override fun onCreate() {
        super.onCreate()
        registerActivityLifecycleCallbacks(
            object : ActivityLifecycleCallbacks {
                override fun onActivityCreated(activity: Activity, savedInstanceState: Bundle?) = Unit

                override fun onActivityStarted(activity: Activity) {
                    val fromBackground = startedActivityCount == 0 && !restartingForConfigurationChange
                    startedActivityCount++
                    restartingForConfigurationChange = false
                    if (fromBackground) {
                        applicationScope.launch {
                            try {
                                syncCoordinator.get().onAppForegrounded()
                            } catch (e: CancellationException) {
                                throw e
                            } catch (e: Exception) {
                                try {
                                    Log.w(TAG, "Foreground sync failed: ${e::class.java.simpleName}")
                                } catch (_: Throwable) {
                                    // Plain-JVM tests stub out android.util.Log.
                                }
                            }
                        }
                    }
                }

                override fun onActivityResumed(activity: Activity) = Unit

                override fun onActivityPaused(activity: Activity) = Unit

                override fun onActivityStopped(activity: Activity) {
                    if (startedActivityCount > 0) {
                        startedActivityCount--
                    }
                    restartingForConfigurationChange =
                        startedActivityCount == 0 && activity.isChangingConfigurations
                }

                override fun onActivitySaveInstanceState(activity: Activity, outState: Bundle) = Unit

                override fun onActivityDestroyed(activity: Activity) = Unit
            },
        )
    }

    private companion object {
        const val TAG = "CallReadyApplication"
    }
}
