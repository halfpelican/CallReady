package au.com.callready

import android.app.Application
import dagger.hilt.android.HiltAndroidApp

/**
 * Application entry point. [HiltAndroidApp] makes Hilt generate the app-wide
 * (singleton) dependency container and attach it to this Application.
 */
@HiltAndroidApp
class CallReadyApplication : Application()
