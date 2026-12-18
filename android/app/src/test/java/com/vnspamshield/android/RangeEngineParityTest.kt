package com.vnspamshield.android

import com.vnspamshield.android.engine.RangeEngine
import com.vnspamshield.android.engine.VnPhoneParser
import com.vnspamshield.android.model.BlockingSnapshot
import com.vnspamshield.android.model.EnginePlan
import com.vnspamshield.android.model.NumberCheckResult
import com.vnspamshield.android.model.PhoneRange
import com.vnspamshield.android.model.PrefixRule
import com.vnspamshield.android.model.WhitelistEntry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import kotlin.random.Random

class RangeEngineParityTest {

    @Test
    fun defaultFiveRulesYieldExact4100000SortedDisjointRanges() {
        val rules = listOf("02489", "02889", "025889", "02883", "02499").map {
            PrefixRule(rawInput = it)
        }
        val snapshot = BlockingSnapshot(rules = rules, whitelist = emptyList())

        val plan = RangeEngine.buildPlan(snapshot)

        assertEquals(4_100_000L, plan.totalBlockedNumbers)
        assertEquals(0, plan.appliedWhitelistCount)
        assertEquals(5, plan.enabledRulesCount)
        assertEquals(
            listOf(
                PhoneRange(842_489_000_000L, 842_489_999_999L),
                PhoneRange(842_499_000_000L, 842_499_999_999L),
                PhoneRange(842_588_900_000L, 842_588_999_999L),
                PhoneRange(842_883_000_000L, 842_883_999_999L),
                PhoneRange(842_889_000_000L, 842_889_999_999L)
            ),
            plan.effectiveRanges
        )
        assertStrictAscendingAndDisjoint(plan)
    }

    @Test
    fun overlappingNestedAndAdjacentRangesMergeWithoutDoubleCounting() {
        val overlappingSnapshot = BlockingSnapshot(
            rules = listOf(
                PrefixRule(rawInput = "024891"),
                PrefixRule(rawInput = "02489"),
                PrefixRule(rawInput = "024890"),
                PrefixRule(rawInput = "+842489")
            )
        )
        val overlappingPlan = RangeEngine.buildPlan(overlappingSnapshot)
        assertEquals(1_000_000L, overlappingPlan.totalBlockedNumbers)
        assertEquals(4, overlappingPlan.enabledRulesCount)
        assertEquals(
            listOf(PhoneRange(842_489_000_000L, 842_489_999_999L)),
            overlappingPlan.effectiveRanges
        )
        assertStrictAscendingAndDisjoint(overlappingPlan)

        // Adjacent ranges: 024890 (..099999) + 024891 (..199999) coalesce across boundary,
        // while 024893 (..399999) remains separate after gap 024892.
        val adjacentSnapshot = BlockingSnapshot(
            rules = listOf(
                PrefixRule(rawInput = "024891"),
                PrefixRule(rawInput = "024893"),
                PrefixRule(rawInput = "024890")
            )
        )
        val adjacentPlan = RangeEngine.buildPlan(adjacentSnapshot)
        assertEquals(300_000L, adjacentPlan.totalBlockedNumbers)
        assertEquals(
            listOf(
                PhoneRange(842_489_000_000L, 842_489_199_999L),
                PhoneRange(842_489_300_000L, 842_489_399_999L)
            ),
            adjacentPlan.effectiveRanges
        )
        assertStrictAscendingAndDisjoint(adjacentPlan)
    }

    @Test
    fun disabledAndInvalidRulesAreExcludedCleanly() {
        val disabledRule = PrefixRule(rawInput = "02889", isEnabled = false)
        val enabledRule = PrefixRule(rawInput = "02489", isEnabled = true)
        val invalidRule = PrefixRule(rawInput = "00", isEnabled = true)

        val snapshot = BlockingSnapshot(
            rules = listOf(enabledRule, disabledRule, invalidRule)
        )

        val plan = RangeEngine.buildPlan(snapshot)
        assertEquals(2, plan.enabledRulesCount) // enabledRule + invalidRule (invalid has null range)
        assertEquals(1_000_000L, plan.totalBlockedNumbers)
        assertEquals(
            listOf(PhoneRange(842_489_000_000L, 842_489_999_999L)),
            plan.effectiveRanges
        )

        assertEquals(
            NumberCheckResult.Allowed(842_889_123_456L),
            RangeEngine.evaluateNumber("02889123456", snapshot)
        )
        assertEquals(
            NumberCheckResult.Blocked(listOf(enabledRule), 842_489_123_456L),
            RangeEngine.evaluateNumber("02489123456", snapshot)
        )
    }

    @Test
    fun whitelistSubtractionHandlesBoundariesConsecutiveDuplicatesAndNeighbors() {
        val blockedRule = PrefixRule(rawInput = "02489")
        val whitelist = listOf(
            WhitelistEntry(rawNumber = "0901234567", note = "Outside below"),
            WhitelistEntry(rawNumber = "842489000000", note = "Start boundary"),
            WhitelistEntry(rawNumber = "02489100000", note = "Consecutive A"),
            WhitelistEntry(rawNumber = "02489100001", note = "Consecutive B"),
            WhitelistEntry(rawNumber = "+842489500000", note = "Middle"),
            WhitelistEntry(rawNumber = "02489500000", note = "Duplicate middle"),
            WhitelistEntry(rawNumber = "842489999999", note = "End boundary"),
            WhitelistEntry(rawNumber = "02899123456", note = "Outside above"),
            WhitelistEntry(rawNumber = "not-a-number", note = "Invalid ignored")
        )
        val snapshot = BlockingSnapshot(rules = listOf(blockedRule), whitelist = whitelist)

        val plan = RangeEngine.buildPlan(snapshot)
        assertEquals(5, plan.appliedWhitelistCount)
        assertEquals(999_995L, plan.totalBlockedNumbers)
        assertEquals(
            listOf(
                PhoneRange(842_489_000_001L, 842_489_099_999L),
                PhoneRange(842_489_100_002L, 842_489_499_999L),
                PhoneRange(842_489_500_001L, 842_489_999_998L)
            ),
            plan.effectiveRanges
        )
        assertStrictAscendingAndDisjoint(plan)

        val expectedWhitelisted = listOf(
            "02489000000" to 842_489_000_000L,
            "02489100000" to 842_489_100_000L,
            "02489100001" to 842_489_100_001L,
            "02489500000" to 842_489_500_000L,
            "+842489999999" to 842_489_999_999L,
            "0901234567" to 84_901_234_567L
        )
        for ((raw, expectedE164) in expectedWhitelisted) {
            val check = RangeEngine.evaluateNumber(raw, snapshot)
            if (check !is NumberCheckResult.Whitelisted) {
                fail("Expected $raw to be Whitelisted, got $check")
                return
            }
            assertEquals(expectedE164, check.normalizedE164)
        }

        val expectedBlockedNeighbors = listOf(
            "02489000001" to 842_489_000_001L,
            "02489100002" to 842_489_100_002L,
            "02489499999" to 842_489_499_999L,
            "02489500001" to 842_489_500_001L,
            "02489999998" to 842_489_999_998L
        )
        for ((raw, expectedE164) in expectedBlockedNeighbors) {
            val check = RangeEngine.evaluateNumber(raw, snapshot)
            assertEquals(
                NumberCheckResult.Blocked(listOf(blockedRule), expectedE164),
                check
            )
        }
    }

    @Test
    fun hotlineAndCustomLengthRulesEvaluateAccurately() {
        val hotlineRule = PrefixRule(rawInput = "19001000")
        val customLengthRule = PrefixRule(rawInput = "02489", customDomesticLength = 8)
        val snapshot = BlockingSnapshot(
            rules = listOf(hotlineRule, customLengthRule),
            whitelist = listOf(WhitelistEntry(rawNumber = "02489123"))
        )

        val plan = RangeEngine.buildPlan(snapshot)
        assertEquals(1_000L, plan.totalBlockedNumbers) // 1 (hotline) + 1000 (custom) - 1 (whitelist)
        assertEquals(1, plan.appliedWhitelistCount)

        assertEquals(
            NumberCheckResult.Blocked(listOf(hotlineRule), 8_419_001_000L),
            RangeEngine.evaluateNumber("1900 1000", snapshot)
        )
        val customWhitelistCheck = RangeEngine.evaluateNumber("02489123", snapshot)
        assertTrue(customWhitelistCheck is NumberCheckResult.Whitelisted)
        assertEquals(
            NumberCheckResult.Blocked(listOf(customLengthRule), 842_489_124L),
            RangeEngine.evaluateNumber("02489124", snapshot)
        )
        assertTrue(RangeEngine.evaluateNumber("invalid!", snapshot) is NumberCheckResult.Invalid)
    }

    @Test
    fun stressTest1000WhitelistNumbersSubtractedFromOverlappingRanges() {
        // Mirrors Scenario 3 in scripts/benchmark_sharding.py: 50 overlapping/nested/formatted prefixes.
        val prefixes = listOf(
            "0591", "0592", "0388", "0777", "0888", "0999",
            "+84591", "84 591 xxxx",
            "05910", "05911", "05912", "05913", "05914",
            "05915", "05916", "05917", "05918", "05919",
            "059200", "059201", "059202",
            "03880", "03881", "03882",
            "07777", "08888", "09999",
            "84.777.7xxxx",
            "02489", "+842489", "84-2489-xxxx",
            "024890", "024891", "024892", "024893", "024894",
            "0248910", "0248911", "0248912",
            "02883", "028830", "028831", "028832",
            "02889", "028890", "028891", "028899",
            "025889", "0258890", "0258891"
        )
        assertEquals(50, prefixes.size)

        val rules = prefixes.map { PrefixRule(rawInput = it) }
        val basePlan = RangeEngine.buildPlan(BlockingSnapshot(rules = rules))
        assertEquals(9_100_000L, basePlan.totalBlockedNumbers)

        // Build 1,000 unique whitelist E.164 numbers inside basePlan.effectiveRanges
        // including boundary hits (start, end, consecutive pairs) and deterministic random interior points.
        val rng = Random(20261217)
        val holeE164s = LinkedHashSet<Long>(1000)
        for (interval in basePlan.effectiveRanges.take(4)) {
            holeE164s.add(interval.start)
            holeE164s.add(interval.end)
            if (interval.count >= 10L) {
                holeE164s.add(interval.start + 5L)
                holeE164s.add(interval.start + 6L)
            }
        }
        val merged = basePlan.effectiveRanges
        while (holeE164s.size < 1000) {
            val chosen = merged[rng.nextInt(merged.size)]
            val offset = rng.nextLong(chosen.count)
            holeE164s.add(chosen.start + offset)
        }
        assertEquals(1000, holeE164s.size)

        val formattedWhitelist = holeE164s.sorted().mapIndexed { idx, e164 ->
            val national = e164.toString().substring(2)
            val raw = when (idx % 4) {
                0 -> "0$national"
                1 -> "+84$national"
                2 -> "84 ${national.substring(0, 3)} ${national.substring(3)}"
                else -> "0${national.substring(0, 3)}-${national.substring(3, 6)}-${national.substring(6)}"
            }
            WhitelistEntry(rawNumber = raw)
        }

        val stressSnapshot = BlockingSnapshot(rules = rules, whitelist = formattedWhitelist)
        val stressPlan = RangeEngine.buildPlan(stressSnapshot)

        assertEquals(1000, stressPlan.appliedWhitelistCount)
        assertEquals(50, stressPlan.enabledRulesCount)
        assertEquals(9_100_000L - 1_000L, stressPlan.totalBlockedNumbers)
        assertStrictAscendingAndDisjoint(stressPlan)

        // Two-pointer proof: zero whitelisted E.164 numbers appear inside any effective range.
        val sortedHoles = holeE164s.sorted()
        var holeIdx = 0
        for (range in stressPlan.effectiveRanges) {
            while (holeIdx < sortedHoles.size && sortedHoles[holeIdx] < range.start) {
                holeIdx++
            }
            if (holeIdx < sortedHoles.size && sortedHoles[holeIdx] <= range.end) {
                fail("Whitelist leak found: ${sortedHoles[holeIdx]} inside $range")
            }
        }

        // Verify evaluateNumber reports Whitelisted for EVERY single one of the 1,000 holes (no leaks),
        // and Blocked for non-whitelisted numbers inside effectiveRanges.
        for (entry in formattedWhitelist) {
            val result = RangeEngine.evaluateNumber(entry.rawNumber, stressSnapshot)
            assertTrue(
                "Expected ${entry.rawNumber} to evaluate as Whitelisted, got $result",
                result is NumberCheckResult.Whitelisted
            )
        }

        val sampleBlockedCandidates = listOf(
            84_591_000_001L,
            84_591_555_555L,
            842_489_222_222L,
            842_883_111_111L,
            842_588_944_444L
        ).filter { it !in holeE164s }
        assertTrue(sampleBlockedCandidates.isNotEmpty())
        for (candidate in sampleBlockedCandidates) {
            val res = RangeEngine.evaluateNumber("+$candidate", stressSnapshot)
            assertTrue("Expected +$candidate to be Blocked, got $res", res is NumberCheckResult.Blocked)
        }
    }

    private fun assertStrictAscendingAndDisjoint(plan: EnginePlan) {
        var prevEnd: Long? = null
        var computedTotal = 0L

        for (range in plan.effectiveRanges) {
            assertTrue("Inverted range: $range", range.start <= range.end)
            prevEnd?.let { prev ->
                assertTrue(
                    "Expected strict ascending disjoint ranges: prevEnd=$prev < start=${range.start}",
                    prev < range.start
                )
            }
            prevEnd = range.end
            computedTotal += range.count
        }
        assertEquals(plan.totalBlockedNumbers, computedTotal)
    }
}
