package au.com.callready.data.remote

import java.io.ByteArrayOutputStream
import okhttp3.ResponseBody

private const val DEFAULT_MAX_ERROR_BODY_BYTES = 65_536
private const val READ_BUFFER_BYTES = 4_096

/**
 * Reads at most [maxBytes] bytes as UTF-8 from an error [ResponseBody] so an oversized error
 * response cannot cause unbounded heap growth.
 */
internal fun ResponseBody.readBoundedUtf8(maxBytes: Int = DEFAULT_MAX_ERROR_BODY_BYTES): String {
    require(maxBytes >= 0) { "maxBytes must be non-negative" }
    return use { body ->
        val input = body.byteStream()
        val output = ByteArrayOutputStream(minOf(maxBytes, READ_BUFFER_BYTES))
        val buffer = ByteArray(READ_BUFFER_BYTES)
        var remaining = maxBytes
        while (remaining > 0) {
            val read = input.read(buffer, 0, minOf(buffer.size, remaining))
            if (read <= 0) break
            output.write(buffer, 0, read)
            remaining -= read
        }
        String(output.toByteArray(), Charsets.UTF_8)
    }
}
