package au.com.callready.data.demo

import androidx.annotation.WorkerThread
import java.io.IOException

/**
 * Where the demo files come from. In the app they are the APK's `assets/demo-data/`
 * ([AssetDemoDataSource]), which the Gradle build copies from the repo's top-level `demo-data/`.
 * Tests can wrap a source to change one file and prove the loader rejects it.
 *
 * Kept to raw bytes so that every rule about decoding and checking the files lives in one place,
 * [DemoDataReader].
 */
interface DemoDataSource {

    /**
     * Returns the bytes of the file at [path], relative to `demo-data/` with forward slashes (for
     * example `job-ads/health-intern.txt`). Blocking I/O: call it off the main thread.
     *
     * @throws IOException if the file does not exist or cannot be read.
     */
    @WorkerThread
    @Throws(IOException::class)
    fun read(path: String): ByteArray
}
