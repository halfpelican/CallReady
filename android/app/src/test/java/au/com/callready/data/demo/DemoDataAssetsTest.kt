package au.com.callready.data.demo

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import au.com.callready.testing.DemoDataTesting.assetDemoDataSource
import au.com.callready.testing.DemoDataTesting.rawBundledFiles
import java.io.IOException
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * The app's assets under demo-data/ are a build-time copy of the repo's top-level demo-data/
 * (the Gradle task bundleDebugDemoDataAssets), not a second copy kept by hand.
 */
@RunWith(AndroidJUnit4::class)
class DemoDataAssetsTest {

    private val assets = ApplicationProvider.getApplicationContext<Context>().assets
    private val source = assetDemoDataSource()

    @Test
    fun `every json and txt file in demo-data is bundled byte for byte`() {
        val raw = rawBundledFiles()
        assertTrue(raw.size >= 9)
        for ((path, file) in raw) {
            assertArrayEquals(path, file.readBytes(), source.read(path))
        }
    }

    @Test
    fun `nothing else is bundled under demo-data, and the README stays out`() {
        assertEquals(rawBundledFiles().keys, listAssets(AssetDemoDataSource.ASSET_DIRECTORY).toSet())
        val readme = runCatching { source.read("README.md") }.exceptionOrNull()
        assertTrue("README.md should not be bundled, got $readme", readme is IOException)
    }

    /** Every file under [dir] in the assets, relative to it. */
    private fun listAssets(dir: String, prefix: String = ""): List<String> =
        assets.list(dir).orEmpty().flatMap { name ->
            val children = assets.list("$dir/$name").orEmpty()
            if (children.isEmpty()) listOf("$prefix$name") else listAssets("$dir/$name", "$prefix$name/")
        }
}
