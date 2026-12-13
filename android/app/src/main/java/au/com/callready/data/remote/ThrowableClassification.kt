package au.com.callready.data.remote

import java.security.cert.CertificateException
import javax.net.ssl.SSLException

private const val MAX_EXCEPTION_NODES = 16

/** Walks [Throwable.cause] and suppressed exceptions up to a bounded depth to detect TLS errors. */
internal fun Throwable.hasTlsCause(): Boolean {
    val queue = ArrayDeque<Throwable>()
    val visited = HashSet<Throwable>()
    queue.add(this)
    while (queue.isNotEmpty() && visited.size < MAX_EXCEPTION_NODES) {
        val current = queue.removeFirst()
        if (!visited.add(current)) continue
        if (current is SSLException || current is CertificateException) {
            return true
        }
        current.cause?.let { queue.add(it) }
        current.suppressedExceptions.forEach { queue.add(it) }
    }
    return false
}
