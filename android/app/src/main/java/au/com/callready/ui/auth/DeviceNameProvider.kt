package au.com.callready.ui.auth

import android.os.Build
import javax.inject.Inject
import javax.inject.Singleton

/** Supplies a plain, human-readable label for this phone (never a hardware identifier). */
interface DeviceNameProvider {
    fun defaultDeviceName(): String
}

@Singleton
class DefaultDeviceNameProvider @Inject constructor() : DeviceNameProvider {

    override fun defaultDeviceName(): String = sanitizeDeviceName(Build.MODEL)

    companion object {
        const val FALLBACK_NAME = "Android phone"
        const val MAX_LENGTH = 100

        /**
         * Strips characters in Unicode categories `Cc` (control), `Cf` (format), `Zl` (line
         * separator), `Zp` (paragraph separator), `Co` (private use), `Cn` (unassigned) and `Cs`
         * (lone surrogates), trims whitespace, caps at [MAX_LENGTH] characters without splitting a
         * surrogate pair, and falls back to [FALLBACK_NAME] if blank.
         */
        fun sanitizeDeviceName(raw: String?): String {
            if (raw == null) return FALLBACK_NAME
            val filtered = StringBuilder(raw.length)
            var index = 0
            while (index < raw.length) {
                val ch = raw[index]
                if (Character.isSurrogate(ch)) {
                    if (Character.isHighSurrogate(ch) &&
                        index + 1 < raw.length &&
                        Character.isLowSurrogate(raw[index + 1])
                    ) {
                        val codePoint = Character.toCodePoint(ch, raw[index + 1])
                        if (!isDisallowedCategory(Character.getType(codePoint))) {
                            filtered.append(ch).append(raw[index + 1])
                        }
                        index += 2
                        continue
                    }
                    // Lone surrogate: skip.
                    index += 1
                    continue
                }
                if (!isDisallowedCategory(Character.getType(ch.code))) {
                    filtered.append(ch)
                }
                index += 1
            }

            var trimmed = filtered.toString().trim()
            if (trimmed.isEmpty()) return FALLBACK_NAME

            if (trimmed.length > MAX_LENGTH) {
                trimmed = trimmed.substring(0, MAX_LENGTH)
                if (trimmed.isNotEmpty() && Character.isHighSurrogate(trimmed.last())) {
                    trimmed = trimmed.dropLast(1)
                }
                trimmed = trimmed.trimEnd()
            }
            return trimmed.ifEmpty { FALLBACK_NAME }
        }

        private fun isDisallowedCategory(category: Int): Boolean = when (category) {
            Character.CONTROL.toInt(),
            Character.FORMAT.toInt(),
            Character.LINE_SEPARATOR.toInt(),
            Character.PARAGRAPH_SEPARATOR.toInt(),
            Character.PRIVATE_USE.toInt(),
            Character.UNASSIGNED.toInt(),
            Character.SURROGATE.toInt(),
            -> true
            else -> false
        }
    }
}
