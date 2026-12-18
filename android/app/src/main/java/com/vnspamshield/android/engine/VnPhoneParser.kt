package com.vnspamshield.android.engine

import com.vnspamshield.android.model.ParsedPrefixResult
import com.vnspamshield.android.model.PhoneRange
import com.vnspamshield.android.model.PrefixRule

object VnPhoneParser {
    private val wildcardCharacters = setOf('x', 'X', '*', '#')
    private val ignoredSeparators = setOf(
        ' ', '-', '.', '(', ')', '\t', '\n', '\r',
        '\u00A0', '\u200B', '\u200E', '\u200F',
        '\u202A', '\u202C', '\u202F', '\uFEFF'
    )

    private val areaCodes4: Map<String, String> = mapOf(
        "0203" to "Cố định Quảng Ninh",
        "0204" to "Cố định Bắc Giang",
        "0205" to "Cố định Lạng Sơn",
        "0206" to "Cố định Cao Bằng",
        "0207" to "Cố định Tuyên Quang",
        "0208" to "Cố định Thái Nguyên",
        "0209" to "Cố định Bắc Kạn",
        "0210" to "Cố định Phú Thọ",
        "0211" to "Cố định Vĩnh Phúc",
        "0212" to "Cố định Sơn La",
        "0213" to "Cố định Lai Châu",
        "0214" to "Cố định Lào Cai",
        "0215" to "Cố định Điện Biên",
        "0216" to "Cố định Yên Bái",
        "0218" to "Cố định Hòa Bình",
        "0219" to "Cố định Hà Giang",
        "0220" to "Cố định Hải Dương",
        "0221" to "Cố định Hưng Yên",
        "0222" to "Cố định Bắc Ninh",
        "0225" to "Cố định Hải Phòng",
        "0226" to "Cố định Hà Nam",
        "0227" to "Cố định Thái Bình",
        "0228" to "Cố định Nam Định",
        "0229" to "Cố định Ninh Bình",
        "0232" to "Cố định Quảng Bình",
        "0233" to "Cố định Quảng Trị",
        "0234" to "Cố định Thừa Thiên Huế",
        "0235" to "Cố định Quảng Nam",
        "0236" to "Cố định Đà Nẵng",
        "0237" to "Cố định Thanh Hóa",
        "0238" to "Cố định Nghệ An",
        "0239" to "Cố định Hà Tĩnh",
        "0251" to "Cố định Đồng Nai",
        "0252" to "Cố định Bình Thuận",
        "0254" to "Cố định Bà Rịa - Vũng Tàu",
        "0255" to "Cố định Quảng Ngãi",
        "0256" to "Cố định Bình Định",
        "0257" to "Cố định Phú Yên",
        "0258" to "Cố định Khánh Hòa",
        "0259" to "Cố định Ninh Thuận",
        "0260" to "Cố định Kon Tum",
        "0261" to "Cố định Đắk Nông",
        "0262" to "Cố định Đắk Lắk",
        "0263" to "Cố định Lâm Đồng",
        "0269" to "Cố định Gia Lai",
        "0270" to "Cố định Vĩnh Long",
        "0271" to "Cố định Bình Phước",
        "0272" to "Cố định Long An",
        "0273" to "Cố định Tiền Giang",
        "0274" to "Cố định Bình Dương",
        "0275" to "Cố định Bến Tre",
        "0276" to "Cố định Tây Ninh",
        "0277" to "Cố định Đồng Tháp",
        "0290" to "Cố định Cà Mau",
        "0291" to "Cố định Bạc Liêu",
        "0292" to "Cố định Cần Thơ",
        "0293" to "Cố định Hậu Giang",
        "0294" to "Cố định Trà Vinh",
        "0296" to "Cố định An Giang",
        "0297" to "Cố định Kiên Giang",
        "0299" to "Cố định Sóc Trăng",
        "1800" to "Tổng đài miễn cước (1800)",
        "1900" to "Tổng đài dịch vụ (1900)"
    )

    private val areaAndMobileCodes3: Map<String, String> = mapOf(
        "024" to "Cố định Hà Nội",
        "028" to "Cố định TP.HCM",
        // Viettel
        "086" to "Di động Viettel",
        "096" to "Di động Viettel",
        "097" to "Di động Viettel",
        "098" to "Di động Viettel",
        "032" to "Di động Viettel",
        "033" to "Di động Viettel",
        "034" to "Di động Viettel",
        "035" to "Di động Viettel",
        "036" to "Di động Viettel",
        "037" to "Di động Viettel",
        "038" to "Di động Viettel",
        "039" to "Di động Viettel",
        // MobiFone
        "089" to "Di động MobiFone",
        "090" to "Di động MobiFone",
        "093" to "Di động MobiFone",
        "070" to "Di động MobiFone",
        "079" to "Di động MobiFone",
        "077" to "Di động MobiFone",
        "076" to "Di động MobiFone",
        "078" to "Di động MobiFone",
        // VinaPhone
        "088" to "Di động VinaPhone",
        "091" to "Di động VinaPhone",
        "094" to "Di động VinaPhone",
        "083" to "Di động VinaPhone",
        "084" to "Di động VinaPhone",
        "085" to "Di động VinaPhone",
        "081" to "Di động VinaPhone",
        "082" to "Di động VinaPhone",
        // Vietnamobile
        "092" to "Di động Vietnamobile",
        "052" to "Di động Vietnamobile",
        "056" to "Di động Vietnamobile",
        "058" to "Di động Vietnamobile",
        // Gmobile
        "099" to "Di động Gmobile",
        "059" to "Di động Gmobile",
        // MVNOs
        "087" to "Di động ITelecom",
        "055" to "Di động Wintel"
    )

    fun parseRule(rule: PrefixRule): ParsedPrefixResult =
        parsePrefix(rule.rawInput, customDomesticLength = rule.customDomesticLength)

    fun parsePrefix(rawInput: String, customDomesticLength: Int? = null): ParsedPrefixResult {
        val cleaned = stripFormatting(rawInput)
        if (cleaned.isEmpty()) {
            return invalidPrefixResult("Vui lòng nhập đầu số cần chặn.")
        }

        for (offset in cleaned.indices) {
            val ch = cleaned[offset]
            if (ch == '+') {
                if (offset != 0) {
                    return invalidPrefixResult("Dấu '+' chỉ được phép đặt ở đầu chuỗi (vd: +842489).")
                }
            } else if (!isASCIIDigit(ch) && ch !in wildcardCharacters) {
                return invalidPrefixResult("Đầu số chỉ được chứa chữ số, tiền tố +84 và ký tự đại diện (x, *, #).")
            }
        }

        val domesticRaw = when {
            cleaned.startsWith("+") -> {
                if (!cleaned.startsWith("+84")) {
                    return invalidPrefixResult("Chỉ hỗ trợ đầu số Việt Nam (+84..., 84... hoặc 0...).")
                }
                "0" + cleaned.substring(3)
            }
            cleaned.startsWith("84") -> "0" + cleaned.substring(2)
            else -> cleaned
        }

        // Wildcards may only appear as a contiguous trailing suffix.
        val firstWildcardIdx = domesticRaw.indexOfFirst { it in wildcardCharacters }
        val normalizedPrefix = if (firstWildcardIdx >= 0) {
            for (idx in firstWildcardIdx until domesticRaw.length) {
                if (domesticRaw[idx] !in wildcardCharacters) {
                    return invalidPrefixResult("Ký tự đại diện (x, *, #) chỉ được đặt liên tiếp ở cuối đầu số (vd: 02489xxxx).")
                }
            }
            domesticRaw.substring(0, firstWildcardIdx)
        } else {
            domesticRaw
        }

        if (normalizedPrefix.isEmpty()) {
            return invalidPrefixResult("Cần ít nhất 3 chữ số đầu cố định (vd: 024, 059).")
        }

        if (normalizedPrefix.startsWith("00")) {
            return invalidPrefixResult("Đầu số không hợp lệ (không bắt đầu bằng 00).")
        }

        val isHotline = normalizedPrefix.startsWith("1800") || normalizedPrefix.startsWith("1900")
        if (!normalizedPrefix.startsWith("0") && !isHotline) {
            return invalidPrefixResult("Đầu số Việt Nam phải bắt đầu bằng 0, +84, 84 hoặc tổng đài 1800/1900.")
        }

        if (normalizedPrefix.length < 3) {
            return invalidPrefixResult("Đầu số quá ngắn (cần tối thiểu 3 chữ số như 024 hoặc 059 để tránh chặn nhầm quá rộng).")
        }

        val totalDomesticDigits = when {
            customDomesticLength != null -> {
                if (customDomesticLength !in 8..13) {
                    return invalidPrefixResult("Độ dài số nội địa tùy chỉnh phải từ 8 đến 13 chữ số.")
                }
                customDomesticLength
            }
            normalizedPrefix.startsWith("02") -> 11
            isMobilePrefix(normalizedPrefix) -> 10
            isHotline -> {
                if (normalizedPrefix.length in 8..11) {
                    normalizedPrefix.length
                } else {
                    return invalidPrefixResult("Đầu số tổng đài 1800/1900 có thể dài 8 hoặc 10 số. Vui lòng bật 'Tùy chỉnh độ dài số' (8–13 số).")
                }
            }
            else -> {
                return invalidPrefixResult("Đầu số không thuộc dải cố định (02) hay di động (03/05/07/08/09). Vui lòng bật 'Tùy chỉnh độ dài số' (8–13 số).")
            }
        }

        if (normalizedPrefix.length > totalDomesticDigits) {
            return invalidPrefixResult("Đầu số '$normalizedPrefix' dài ${normalizedPrefix.length} chữ số, vượt quá tổng độ dài $totalDomesticDigits số.")
        }

        val remainingDigits = totalDomesticDigits - normalizedPrefix.length
        val e164Prefix = if (normalizedPrefix.startsWith("0")) {
            "84" + normalizedPrefix.substring(1)
        } else {
            "84" + normalizedPrefix
        }

        val startBase = e164Prefix.toLongOrNull()
            ?: return invalidPrefixResult("Không thể tính dải số hợp lệ từ đầu số đã nhập.")

        var start = startBase
        var end = startBase
        for (i in 0 until remainingDigits) {
            if (start > Long.MAX_VALUE / 10L || end > (Long.MAX_VALUE - 9L) / 10L) {
                return invalidPrefixResult("Không thể tính dải số hợp lệ từ đầu số đã nhập.")
            }
            start *= 10L
            end = end * 10L + 9L
        }

        val wildcardSuffix = "x".repeat(remainingDigits)
        val domesticPattern = normalizedPrefix + wildcardSuffix
        val e164Preview = if (remainingDigits == 0) {
            formatE164Display(start)
        } else {
            val nationalPrefix = e164Prefix.substring(2)
            "+84 $nationalPrefix$wildcardSuffix"
        }

        return ParsedPrefixResult(
            isValid = true,
            normalizedPrefix = normalizedPrefix,
            domesticPattern = domesticPattern,
            e164Preview = e164Preview,
            regionLabel = regionDescription(forDomesticPrefix = normalizedPrefix),
            totalDomesticDigits = totalDomesticDigits,
            range = PhoneRange(start = start, end = end),
            errorMessage = null
        )
    }

    fun normalizeSingleNumber(raw: String): Long? {
        val cleaned = stripFormatting(raw)
        if (cleaned.isEmpty()) return null

        val digitsAfterCountry = when {
            cleaned.startsWith("+84") -> cleaned.substring(3)
            cleaned.startsWith("84") -> cleaned.substring(2)
            cleaned.startsWith("0") -> cleaned.substring(1)
            cleaned.startsWith("1800") || cleaned.startsWith("1900") -> cleaned
            else -> return null
        }

        if (digitsAfterCountry.isEmpty() || digitsAfterCountry.startsWith("0")) {
            return null
        }
        for (i in digitsAfterCountry.indices) {
            if (!isASCIIDigit(digitsAfterCountry[i])) {
                return null
            }
        }

        if (digitsAfterCountry.startsWith("1800") || digitsAfterCountry.startsWith("1900")) {
            if (digitsAfterCountry.length !in 8..11) {
                return null
            }
            return ("84" + digitsAfterCountry).toLongOrNull()
        }

        val e164String = "84" + digitsAfterCountry
        if (e164String.length !in 9..14) {
            return null
        }

        return e164String.toLongOrNull()
    }

    fun formatE164Display(number: Long): String {
        val raw = number.toString()
        if (!raw.startsWith("84") || raw.length < 10) {
            return "+$raw"
        }

        val national = raw.substring(2)
        if ((national.startsWith("24") || national.startsWith("28")) && national.length == 10) {
            val p1 = national.substring(0, 2)
            val p2 = national.substring(2, 6)
            val p3 = national.substring(6)
            return "+84 $p1 $p2 $p3"
        }

        if (national.startsWith("2") && national.length == 10) {
            val p1 = national.substring(0, 3)
            val p2 = national.substring(3, 6)
            val p3 = national.substring(6)
            return "+84 $p1 $p2 $p3"
        }

        if (national.length == 9) {
            val p1 = national.substring(0, 3)
            val p2 = national.substring(3, 6)
            val p3 = national.substring(6)
            return "+84 $p1 $p2 $p3"
        }

        return "+84 $national"
    }

    fun parseBulkPrefixes(text: String): List<String> {
        val seen = LinkedHashSet<String>()
        val result = ArrayList<String>()
        var tokenStart = -1

        for (i in 0..text.length) {
            val isSeparator = if (i == text.length) {
                true
            } else {
                val ch = text[i]
                ch == ',' || ch == ';' || ch.isWhitespace() || Character.isSpaceChar(ch)
            }
            if (isSeparator) {
                if (tokenStart >= 0) {
                    val token = text.substring(tokenStart, i)
                    if (seen.add(token)) {
                        result.add(token)
                    }
                    tokenStart = -1
                }
            } else if (tokenStart < 0) {
                tokenStart = i
            }
        }
        return result
    }

    fun regionDescription(forDomesticPrefix: String): String {
        val cleaned = stripFormatting(forDomesticPrefix)
        val domestic = when {
            cleaned.startsWith("+84") -> "0" + cleaned.substring(3)
            cleaned.startsWith("84") -> "0" + cleaned.substring(2)
            else -> cleaned
        }

        if (domestic.length >= 4) {
            areaCodes4[domestic.substring(0, 4)]?.let { return it }
        }

        if (domestic.length >= 3) {
            areaAndMobileCodes3[domestic.substring(0, 3)]?.let { return it }
        }

        if (domestic.startsWith("02")) {
            return "Cố định / VoIP"
        }

        if (isMobilePrefix(domestic)) {
            return "Di động Việt Nam"
        }

        if (domestic.startsWith("1800")) {
            return "Tổng đài miễn cước (1800)"
        }

        if (domestic.startsWith("1900")) {
            return "Tổng đài dịch vụ (1900)"
        }

        return "Đầu số tùy chỉnh"
    }

    fun formatVnCount(value: Long): String {
        val raw = value.toString()
        val isNegative = raw.startsWith('-')
        val digits = if (isNegative) raw.substring(1) else raw
        val len = digits.length
        if (len <= 3) return raw

        val separatorCount = (len - 1) / 3
        val sb = StringBuilder(len + separatorCount + if (isNegative) 1 else 0)
        if (isNegative) sb.append('-')
        for (i in 0 until len) {
            if (i > 0 && (len - i) % 3 == 0) {
                sb.append('.')
            }
            sb.append(digits[i])
        }
        return sb.toString()
    }

    private fun stripFormatting(raw: String): String {
        val sb = StringBuilder(raw.length)
        for (i in raw.indices) {
            val ch = raw[i]
            if (!ch.isWhitespace() && ch !in ignoredSeparators) {
                sb.append(ch)
            }
        }
        return sb.toString()
    }

    private fun isASCIIDigit(ch: Char): Boolean = ch in '0'..'9'

    private fun isMobilePrefix(domestic: String): Boolean =
        domestic.startsWith("03") ||
            domestic.startsWith("05") ||
            domestic.startsWith("07") ||
            domestic.startsWith("08") ||
            domestic.startsWith("09")

    private fun invalidPrefixResult(message: String): ParsedPrefixResult =
        ParsedPrefixResult(
            isValid = false,
            normalizedPrefix = "",
            domesticPattern = "",
            e164Preview = "",
            regionLabel = "",
            totalDomesticDigits = 0,
            range = null,
            errorMessage = message
        )
}
