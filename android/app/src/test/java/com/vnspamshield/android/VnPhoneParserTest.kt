package com.vnspamshield.android

import com.vnspamshield.android.engine.VnPhoneParser
import com.vnspamshield.android.model.PhoneRange
import com.vnspamshield.android.model.PrefixRule
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class VnPhoneParserTest {

    @Test
    fun defaultFivePrefixesExpandToExpectedRangesAndRegions() {
        data class Expectation(
            val input: String,
            val start: Long,
            val end: Long,
            val count: Long,
            val digits: Int,
            val region: String,
            val domesticPattern: String,
            val e164Preview: String
        )

        val expectations = listOf(
            Expectation(
                input = "02489",
                start = 842_489_000_000L,
                end = 842_489_999_999L,
                count = 1_000_000L,
                digits = 11,
                region = "Cố định Hà Nội",
                domesticPattern = "02489xxxxxx",
                e164Preview = "+84 2489xxxxxx"
            ),
            Expectation(
                input = "02889",
                start = 842_889_000_000L,
                end = 842_889_999_999L,
                count = 1_000_000L,
                digits = 11,
                region = "Cố định TP.HCM",
                domesticPattern = "02889xxxxxx",
                e164Preview = "+84 2889xxxxxx"
            ),
            Expectation(
                input = "025889",
                start = 842_588_900_000L,
                end = 842_588_999_999L,
                count = 100_000L,
                digits = 11,
                region = "Cố định Khánh Hòa",
                domesticPattern = "025889xxxxx",
                e164Preview = "+84 25889xxxxx"
            ),
            Expectation(
                input = "02883",
                start = 842_883_000_000L,
                end = 842_883_999_999L,
                count = 1_000_000L,
                digits = 11,
                region = "Cố định TP.HCM",
                domesticPattern = "02883xxxxxx",
                e164Preview = "+84 2883xxxxxx"
            ),
            Expectation(
                input = "02499",
                start = 842_499_000_000L,
                end = 842_499_999_999L,
                count = 1_000_000L,
                digits = 11,
                region = "Cố định Hà Nội",
                domesticPattern = "02499xxxxxx",
                e164Preview = "+84 2499xxxxxx"
            )
        )

        for (item in expectations) {
            val parsed = VnPhoneParser.parsePrefix(item.input)
            assertTrue("Expected ${item.input} to be valid", parsed.isValid)
            assertNull(parsed.errorMessage)
            assertEquals(item.input, parsed.normalizedPrefix)
            assertEquals(item.digits, parsed.totalDomesticDigits)
            assertEquals(item.region, parsed.regionLabel)
            assertEquals(item.domesticPattern, parsed.domesticPattern)
            assertEquals(item.e164Preview, parsed.e164Preview)
            assertEquals(PhoneRange(start = item.start, end = item.end), parsed.range)
            assertEquals(item.count, parsed.range?.count)

            val fromRule = VnPhoneParser.parseRule(PrefixRule(rawInput = item.input))
            assertEquals(parsed, fromRule)
        }
    }

    @Test
    fun formattedWildcardsAndBidiInvisibleCharactersParseCleanly() {
        val e164Wildcard = VnPhoneParser.parsePrefix("+84 24 8912 xxxx")
        assertTrue(e164Wildcard.isValid)
        assertEquals("0248912", e164Wildcard.normalizedPrefix)
        assertEquals(11, e164Wildcard.totalDomesticDigits)
        assertEquals("0248912xxxx", e164Wildcard.domesticPattern)
        assertEquals(PhoneRange(842_489_120_000L, 842_489_129_999L), e164Wildcard.range)
        assertEquals(10_000L, e164Wildcard.range?.count)

        val hyphen84 = VnPhoneParser.parsePrefix("84-24-89")
        assertTrue(hyphen84.isValid)
        assertEquals("02489", hyphen84.normalizedPrefix)
        assertEquals(PhoneRange(842_489_000_000L, 842_489_999_999L), hyphen84.range)

        val starHash = VnPhoneParser.parsePrefix("02489*#")
        assertTrue(starHash.isValid)
        assertEquals("02489", starHash.normalizedPrefix)
        assertEquals(PhoneRange(842_489_000_000L, 842_489_999_999L), starHash.range)

        val mixedWildcards = VnPhoneParser.parsePrefix("0598###XXX")
        assertTrue(mixedWildcards.isValid)
        assertEquals("0598", mixedWildcards.normalizedPrefix)
        assertEquals(PhoneRange(84_598_000_000L, 84_598_999_999L), mixedWildcards.range)

        val bidiPrefix = VnPhoneParser.parsePrefix("\u202A\u200B+84\u00A0(24)\u202F89.xx\u200E\u200F\u202C\uFEFF")
        assertTrue(bidiPrefix.isValid)
        assertEquals("02489", bidiPrefix.normalizedPrefix)
        assertEquals(PhoneRange(842_489_000_000L, 842_489_999_999L), bidiPrefix.range)

        val nbspWildcard = VnPhoneParser.parsePrefix("024\u00A089**")
        assertTrue(nbspWildcard.isValid)
        assertEquals("02489", nbspWildcard.normalizedPrefix)

        assertEquals(
            842_489_123_456L,
            VnPhoneParser.normalizeSingleNumber("\u202A\u200B+84\u00A024\u00A08912\u00A03456\u202C\uFEFF")
        )
        assertEquals(
            842_489_123_456L,
            VnPhoneParser.normalizeSingleNumber("84-24-8912-3456")
        )
        assertEquals(
            842_489_123_456L,
            VnPhoneParser.normalizeSingleNumber("02489123456")
        )
    }

    @Test
    fun invalidPrefixAndSingleNumberInputsAreRejected() {
        val invalidPrefixes = listOf(
            "",
            "   \t\n ",
            "\u200B\u00A0",
            "0",
            "02",
            "05",
            "00",
            "00842489",
            "+84002489",
            "abc",
            "xxx",
            "024x89",
            "024*89",
            "024#89",
            "+14155552671",
            "+12489",
            "24+89",
            "12345",
            "024891234567", // 12 digits exceeds default 11 for 02x
            "05981234567"   // 11 digits exceeds default 10 for mobile
        )

        for (input in invalidPrefixes) {
            val result = VnPhoneParser.parsePrefix(input)
            assertFalse("Expected '$input' to be invalid", result.isValid)
            assertNull("Expected null range for '$input'", result.range)
            assertNotNull("Expected errorMessage for '$input'", result.errorMessage)
        }

        val invalidSingleNumbers = listOf(
            "",
            "   \u200B ",
            "02489xxxx",
            "0012345678",
            "+84012345678",
            "84012345678",
            "+14155552671",
            "12345",
            "190012",
            "024890", // 6 digits -> e164 length 8 < 9
            "02489123456789" // 14 domestic digits -> e164 length 15 > 14
        )
        for (raw in invalidSingleNumbers) {
            assertNull("Expected normalizeSingleNumber('$raw') to be null", VnPhoneParser.normalizeSingleNumber(raw))
        }
    }

    @Test
    fun hotline1800And1900ParsingAndNormalization() {
        val hotline1900Exact = VnPhoneParser.parsePrefix("19001000")
        assertTrue(hotline1900Exact.isValid)
        assertEquals("19001000", hotline1900Exact.normalizedPrefix)
        assertEquals(8, hotline1900Exact.totalDomesticDigits)
        assertEquals("Tổng đài dịch vụ (1900)", hotline1900Exact.regionLabel)
        assertEquals(PhoneRange(8_419_001_000L, 8_419_001_000L), hotline1900Exact.range)
        assertEquals(1L, hotline1900Exact.range?.count)

        val hotline1800TenDigit = VnPhoneParser.parsePrefix("1800 1091 00")
        assertTrue(hotline1800TenDigit.isValid)
        assertEquals("1800109100", hotline1800TenDigit.normalizedPrefix)
        assertEquals(10, hotline1800TenDigit.totalDomesticDigits)
        assertEquals("Tổng đài miễn cước (1800)", hotline1800TenDigit.regionLabel)
        assertEquals(PhoneRange(841_800_109_100L, 841_800_109_100L), hotline1800TenDigit.range)

        val hotline1800Custom = VnPhoneParser.parsePrefix("1800", customDomesticLength = 8)
        assertTrue(hotline1800Custom.isValid)
        assertEquals(PhoneRange(8_418_000_000L, 8_418_009_999L), hotline1800Custom.range)
        assertEquals(10_000L, hotline1800Custom.range?.count)

        assertFalse(VnPhoneParser.parsePrefix("190012").isValid)
        assertEquals(8_419_001_000L, VnPhoneParser.normalizeSingleNumber("19001000"))
        assertEquals(8_418_001_091L, VnPhoneParser.normalizeSingleNumber("1800 1091"))
        assertEquals(841_900_123_456L, VnPhoneParser.normalizeSingleNumber("+84 1900 123456"))
    }

    @Test
    fun mobilePrefixesExpandToTenDomesticDigitsWithCarrierLabels() {
        val cases = listOf(
            Triple("0598", PhoneRange(84_598_000_000L, 84_598_999_999L), "Di động Gmobile"),
            Triple("059", PhoneRange(84_590_000_000L, 84_599_999_999L), "Di động Gmobile"),
            Triple("032", PhoneRange(84_320_000_000L, 84_329_999_999L), "Di động Viettel"),
            Triple("098", PhoneRange(84_980_000_000L, 84_989_999_999L), "Di động Viettel"),
            Triple("090", PhoneRange(84_900_000_000L, 84_909_999_999L), "Di động MobiFone"),
            Triple("088", PhoneRange(84_880_000_000L, 84_889_999_999L), "Di động VinaPhone"),
            Triple("052", PhoneRange(84_520_000_000L, 84_529_999_999L), "Di động Vietnamobile"),
            Triple("087", PhoneRange(84_870_000_000L, 84_879_999_999L), "Di động ITelecom"),
            Triple("055", PhoneRange(84_550_000_000L, 84_559_999_999L), "Di động Wintel")
        )

        for ((prefix, expectedRange, expectedCarrier) in cases) {
            val parsed = VnPhoneParser.parsePrefix(prefix)
            assertTrue("Expected $prefix to be valid", parsed.isValid)
            assertEquals(10, parsed.totalDomesticDigits)
            assertEquals(expectedRange, parsed.range)
            assertEquals(expectedCarrier, parsed.regionLabel)
        }

        val exactMobile = VnPhoneParser.parsePrefix("0598123456")
        assertTrue(exactMobile.isValid)
        assertEquals(10, exactMobile.totalDomesticDigits)
        assertEquals("+84 598 123 456", exactMobile.e164Preview)
        assertEquals(PhoneRange(84_598_123_456L, 84_598_123_456L), exactMobile.range)
        assertEquals(1L, exactMobile.range?.count)
    }

    @Test
    fun customDomesticLengthBoundsEightThroughThirteen() {
        assertFalse(VnPhoneParser.parsePrefix("02489", customDomesticLength = 7).isValid)
        assertFalse(VnPhoneParser.parsePrefix("02489", customDomesticLength = 14).isValid)
        assertFalse(VnPhoneParser.parsePrefix("024891234", customDomesticLength = 8).isValid)

        val len8 = VnPhoneParser.parsePrefix("02489", customDomesticLength = 8)
        assertTrue(len8.isValid)
        assertEquals(8, len8.totalDomesticDigits)
        assertEquals("02489xxx", len8.domesticPattern)
        assertEquals(PhoneRange(842_489_000L, 842_489_999L), len8.range)
        assertEquals(1_000L, len8.range?.count)

        val len10 = VnPhoneParser.parsePrefix("02489", customDomesticLength = 10)
        assertTrue(len10.isValid)
        assertEquals(10, len10.totalDomesticDigits)
        assertEquals(PhoneRange(84_248_900_000L, 84_248_999_999L), len10.range)

        val len13 = VnPhoneParser.parsePrefix("0123", customDomesticLength = 13)
        assertTrue(len13.isValid)
        assertEquals(13, len13.totalDomesticDigits)
        assertEquals(PhoneRange(84_123_000_000_000L, 84_123_999_999_999L), len13.range)
        assertEquals(1_000_000_000L, len13.range?.count)
    }

    @Test
    fun all63ProvinceAreaCodesAndSpecialRegionDescriptionsMatch() {
        val all63AreaCodes = mapOf(
            "024" to "Cố định Hà Nội",
            "028" to "Cố định TP.HCM",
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
            "0299" to "Cố định Sóc Trăng"
        )

        assertEquals(63, all63AreaCodes.size)
        for ((code, expectedLabel) in all63AreaCodes) {
            assertEquals("Mismatch for $code", expectedLabel, VnPhoneParser.regionDescription(code))
            assertEquals(
                "Mismatch for +84 variant of $code",
                expectedLabel,
                VnPhoneParser.regionDescription("+84 ${code.substring(1)} 99")
            )
            assertEquals(
                "Mismatch for 84 variant of $code",
                expectedLabel,
                VnPhoneParser.regionDescription("84${code.substring(1)}88")
            )
        }

        assertEquals("Tổng đài miễn cước (1800)", VnPhoneParser.regionDescription("18001091"))
        assertEquals("Tổng đài dịch vụ (1900)", VnPhoneParser.regionDescription("19001000"))
        assertEquals("Cố định / VoIP", VnPhoneParser.regionDescription("0298"))
        assertEquals("Di động Việt Nam", VnPhoneParser.regionDescription("0301"))
        assertEquals("Đầu số tùy chỉnh", VnPhoneParser.regionDescription("0123"))
    }

    @Test
    fun bulkPrefixParsingDeduplicatesPreservingOrder() {
        assertEquals(
            listOf("02489", "02889", "025889", "02883", "02499"),
            VnPhoneParser.parseBulkPrefixes("02489, 02889, 025889,02883,02499\n02489")
        )
        assertEquals(
            listOf("02489", "02889", "059"),
            VnPhoneParser.parseBulkPrefixes("  02489 ; 02889\r\n\t059, 02489 ; ; ")
        )
        assertEquals(
            listOf("02489", "02889"),
            VnPhoneParser.parseBulkPrefixes("02489\u00A002889")
        )
        assertEquals(emptyList<String>(), VnPhoneParser.parseBulkPrefixes(" , ; \n\t "))
    }

    @Test
    fun formatVnCountAndE164DisplayFormatting() {
        assertEquals("4.100.000", VnPhoneParser.formatVnCount(4_100_000L))
        assertEquals("100.000", VnPhoneParser.formatVnCount(100_000L))
        assertEquals("1.000", VnPhoneParser.formatVnCount(1_000L))
        assertEquals("999", VnPhoneParser.formatVnCount(999L))
        assertEquals("0", VnPhoneParser.formatVnCount(0L))
        assertEquals("-4.100.000", VnPhoneParser.formatVnCount(-4_100_000L))

        assertEquals("+84 24 8912 3456", VnPhoneParser.formatE164Display(842_489_123_456L))
        assertEquals("+84 28 8312 3456", VnPhoneParser.formatE164Display(842_883_123_456L))
        assertEquals("+84 258 891 2345", VnPhoneParser.formatE164Display(842_588_912_345L))
        assertEquals("+84 598 123 456", VnPhoneParser.formatE164Display(84_598_123_456L))
        assertEquals("+84 19001000", VnPhoneParser.formatE164Display(8_419_001_000L))
    }
}
