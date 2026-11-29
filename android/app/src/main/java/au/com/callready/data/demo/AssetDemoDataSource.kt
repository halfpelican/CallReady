package au.com.callready.data.demo

import android.content.Context
import androidx.annotation.WorkerThread
import dagger.hilt.android.qualifiers.ApplicationContext
import javax.inject.Inject

/**
 * Reads the demo files bundled in the APK under `assets/demo-data/`.
 *
 * The files are not committed under `android/`: the app's Gradle build copies the repo's top-level
 * `demo-data/` (its `.json` and `.txt` files) into a generated assets directory, so the app and the
 * backend read one copy of the demo set.
 */
class AssetDemoDataSource @Inject constructor(
    @param:ApplicationContext private val context: Context,
) : DemoDataSource {

    @WorkerThread
    override fun read(path: String): ByteArray =
        context.assets.open("$ASSET_DIRECTORY/$path").use { it.readBytes() }

    companion object {
        /** The folder inside the APK's assets that holds the demo set. */
        const val ASSET_DIRECTORY: String = "demo-data"
    }
}
