package au.com.callready.config

import android.content.Context
import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.w3c.dom.Element

/**
 * Verifies the manifest permissions, backup exclusions, and default Network Security Configuration
 * required by CR-06 and C-24.
 */
@RunWith(AndroidJUnit4::class)
class BackupAndNetworkConfigTest {

    private val context: Context = ApplicationProvider.getApplicationContext()

    @Test
    fun `merged manifest grants INTERNET, keeps PlatformInitializer, removes WorkManagerInitializer and disables allowBackup`() {
        val packageInfo = context.packageManager.getPackageInfo(
            context.packageName,
            PackageManager.GET_PERMISSIONS or PackageManager.GET_PROVIDERS or PackageManager.GET_META_DATA,
        )
        assertTrue(
            "INTERNET permission must be present",
            packageInfo.requestedPermissions?.contains(android.Manifest.permission.INTERNET) == true,
        )
        val appInfo = context.applicationInfo
        assertEquals(0, appInfo.flags and ApplicationInfo.FLAG_ALLOW_BACKUP)

        val startupProvider = packageInfo.providers
            ?.singleOrNull { it.name == "androidx.startup.InitializationProvider" }
        assertTrue("androidx.startup.InitializationProvider must remain active", startupProvider != null)
        val metaData = startupProvider!!.metaData
        assertTrue(
            "OkHttp PlatformInitializer must remain active in merged manifest",
            metaData?.getString("okhttp3.internal.platform.PlatformInitializer") == "androidx.startup",
        )
        assertFalse(
            "WorkManagerInitializer must be removed from merged manifest",
            metaData?.containsKey("androidx.work.WorkManagerInitializer") == true,
        )
    }

    @Test
    fun `AndroidManifest xml configures INTERNET, selective WorkManagerInitializer removal, allowBackup false and networkSecurityConfig`() {
        val manifestFile = mainFile("AndroidManifest.xml")
        val text = manifestFile.readText()
        assertFalse(text.contains("S5-1"))

        val doc = parseXml(manifestFile)
        val usesPermissions = doc.elementsByTag("uses-permission")
        val internetPermission = usesPermissions.singleOrNull {
            it.getAttribute("android:name") == "android.permission.INTERNET"
        }
        assertTrue("INTERNET permission must be declared", internetPermission != null)
        assertFalse(
            "INTERNET permission must never carry tools:node=remove",
            internetPermission!!.hasAttribute("tools:node"),
        )

        val application = doc.elementsByTag("application").single()
        assertEquals("false", application.getAttribute("android:allowBackup"))
        assertEquals("@xml/network_security_config", application.getAttribute("android:networkSecurityConfig"))
        assertEquals("@xml/data_extraction_rules", application.getAttribute("android:dataExtractionRules"))
        assertEquals("@xml/backup_rules", application.getAttribute("android:fullBackupContent"))

        val startupProvider = application.childElements("provider").single {
            it.getAttribute("android:name") == "androidx.startup.InitializationProvider"
        }
        assertEquals("merge", startupProvider.getAttribute("tools:node"))
        assertEquals("\${applicationId}.androidx-startup", startupProvider.getAttribute("android:authorities"))
        assertEquals("false", startupProvider.getAttribute("android:exported"))

        val removedNodes = doc.elementsByTag("*").filter { it.getAttribute("tools:node") == "remove" }
        assertEquals(1, removedNodes.size)
        val removed = removedNodes.single()
        assertEquals("meta-data", removed.tagName)
        assertEquals("androidx.work.WorkManagerInitializer", removed.getAttribute("android:name"))
    }

    @Test
    fun `data_extraction_rules xml excludes token, database, sharedpref and file in both sections`() {
        val file = mainFile("res/xml/data_extraction_rules.xml")
        val raw = file.readText()
        assertFalse("Must never use <device-to-device>", raw.contains("<device-to-device"))

        val doc = parseXml(file)
        assertTrue(doc.elementsByTag("device-to-device").isEmpty())
        val cloudBackup = doc.elementsByTag("cloud-backup").single()
        val deviceTransfer = doc.elementsByTag("device-transfer").single()

        val expectedExcludes = setOf(
            "root" to "no_backup/device_token.bin",
            "database" to ".",
            "sharedpref" to ".",
            "file" to ".",
        )
        assertEquals(expectedExcludes, excludesIn(cloudBackup))
        assertEquals(expectedExcludes, excludesIn(deviceTransfer))
    }

    @Test
    fun `backup_rules xml excludes token, database, sharedpref and file and fixes API comment`() {
        val file = mainFile("res/xml/backup_rules.xml")
        val raw = file.readText()
        assertFalse(raw.contains("ignored for devices older than API 31"))

        val doc = parseXml(file)
        val root = doc.elementsByTag("full-backup-content").single()
        val expectedExcludes = setOf(
            "root" to "no_backup/device_token.bin",
            "database" to ".",
            "sharedpref" to ".",
            "file" to ".",
        )
        assertEquals(expectedExcludes, excludesIn(root))
    }

    @Test
    fun `main network_security_config xml disables cleartext globally and for localhost with system CAs only`() {
        val file = mainFile("res/xml/network_security_config.xml")
        val raw = file.readText()
        assertFalse(raw.contains("debug-overrides"))
        assertFalse(raw.contains("""src="user""""))
        assertFalse(raw.contains("@raw"))

        val doc = parseXml(file)
        val baseConfig = doc.elementsByTag("base-config").single()
        assertEquals("false", baseConfig.getAttribute("cleartextTrafficPermitted"))
        assertEquals(listOf("system"), certificateSources(baseConfig))

        val domainConfigs = doc.elementsByTag("domain-config")
        assertTrue(domainConfigs.isNotEmpty())
        val coveredDomains = mutableSetOf<String>()
        for (config in domainConfigs) {
            assertEquals("false", config.getAttribute("cleartextTrafficPermitted"))
            assertEquals(listOf("system"), certificateSources(config))
            for (domainEl in config.childElements("domain")) {
                assertEquals("false", domainEl.getAttribute("includeSubdomains"))
                coveredDomains += domainEl.textContent.trim()
            }
        }
        assertEquals(setOf("localhost", "127.0.0.1", "ip6-localhost"), coveredDomains)
    }

    private fun excludesIn(parent: Element): Set<Pair<String, String>> =
        parent.childElements("exclude")
            .map { it.getAttribute("domain") to it.getAttribute("path") }
            .toSet()

    private fun certificateSources(parent: Element): List<String> =
        parent.childElements("trust-anchors")
            .flatMap { it.childElements("certificates") }
            .map { it.getAttribute("src") }

    private fun org.w3c.dom.Document.elementsByTag(tag: String): List<Element> {
        val nodes = getElementsByTagName(tag)
        return (0 until nodes.length).map { nodes.item(it) as Element }
    }

    private fun Element.childElements(tag: String): List<Element> {
        val nodes = getElementsByTagName(tag)
        return (0 until nodes.length).map { nodes.item(it) as Element }
    }

    private fun parseXml(file: File): org.w3c.dom.Document =
        DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(file).apply {
            documentElement.normalize()
        }

    private fun mainFile(relative: String): File {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            listOf(
                File(dir, "src/main/$relative"),
                File(dir, "app/src/main/$relative"),
                File(dir, "android/app/src/main/$relative"),
            ).firstOrNull { it.isFile }?.let { return it }
            dir = dir.parentFile
        }
        error("src/main/$relative not found from ${System.getProperty("user.dir")}")
    }
}
