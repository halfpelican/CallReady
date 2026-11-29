package au.com.callready.data.appinfo

import kotlinx.coroutines.flow.Flow

/** Facts about the installed app build, shown on the hello screen. */
data class AppInfo(val versionName: String)

/**
 * Source of [AppInfo]. Exposed as a [Flow] so the hello screen uses the same
 * repository -> ViewModel -> StateFlow pattern the Room-backed screens will use.
 */
interface AppInfoRepository {
    fun appInfo(): Flow<AppInfo>
}
