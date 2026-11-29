package au.com.callready.data.appinfo

import au.com.callready.BuildConfig
import javax.inject.Inject
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.flowOf

/** Reads [AppInfo] from the generated BuildConfig. No I/O, no network. */
class BuildConfigAppInfoRepository @Inject constructor() : AppInfoRepository {
    override fun appInfo(): Flow<AppInfo> = flowOf(AppInfo(versionName = BuildConfig.VERSION_NAME))
}
