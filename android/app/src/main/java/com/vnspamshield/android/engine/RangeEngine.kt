package com.vnspamshield.android.engine

import com.vnspamshield.android.model.BlockingSnapshot
import com.vnspamshield.android.model.EnginePlan
import com.vnspamshield.android.model.NumberCheckResult
import com.vnspamshield.android.model.PhoneRange

object RangeEngine {

    fun buildPlan(snapshot: BlockingSnapshot): EnginePlan {
        // 1. Collect valid ranges from enabled rules.
        var enabledRulesCount = 0
        val rawRanges = ArrayList<PhoneRange>(snapshot.rules.size)
        for (rule in snapshot.rules) {
            if (!rule.isEnabled) continue
            enabledRulesCount++
            val parsed = VnPhoneParser.parseRule(rule)
            val range = parsed.range
            if (parsed.isValid && range != null && range.count > 0L) {
                rawRanges.add(range)
            }
        }

        // 2. Sort ascending and merge overlapping or adjacent intervals.
        rawRanges.sortWith(compareBy<PhoneRange>({ it.start }, { it.end }))

        val mergedRanges = ArrayList<PhoneRange>(rawRanges.size)
        for (range in rawRanges) {
            val lastIdx = mergedRanges.lastIndex
            if (lastIdx >= 0 && range.start <= mergedRanges[lastIdx].end + 1L) {
                val last = mergedRanges[lastIdx]
                if (range.end > last.end) {
                    mergedRanges[lastIdx] = PhoneRange(start = last.start, end = range.end)
                }
            } else {
                mergedRanges.add(range)
            }
        }

        // 3. Subtract unique normalized whitelist numbers via two-pointer sweep.
        val whitelistSet = HashSet<Long>(snapshot.whitelist.size)
        for (entry in snapshot.whitelist) {
            VnPhoneParser.normalizeSingleNumber(entry.rawNumber)?.let { whitelistSet.add(it) }
        }
        val uniqueWhitelist = whitelistSet.toLongArray().apply { sort() }

        val effectiveRanges = ArrayList<PhoneRange>(mergedRanges.size + uniqueWhitelist.size)
        var appliedWhitelistCount = 0
        var whitelistIndex = 0
        val whitelistSize = uniqueWhitelist.size

        for (range in mergedRanges) {
            while (whitelistIndex < whitelistSize && uniqueWhitelist[whitelistIndex] < range.start) {
                whitelistIndex++
            }

            var cursor = range.start
            while (whitelistIndex < whitelistSize && uniqueWhitelist[whitelistIndex] <= range.end) {
                val whitelisted = uniqueWhitelist[whitelistIndex]
                appliedWhitelistCount++
                if (whitelisted > cursor) {
                    effectiveRanges.add(PhoneRange(start = cursor, end = whitelisted - 1L))
                }
                cursor = whitelisted + 1L
                whitelistIndex++
            }

            if (cursor <= range.end) {
                effectiveRanges.add(PhoneRange(start = cursor, end = range.end))
            }
        }

        var totalBlockedNumbers = 0L
        for (range in effectiveRanges) {
            totalBlockedNumbers += range.count
        }

        return EnginePlan(
            effectiveRanges = effectiveRanges,
            totalBlockedNumbers = totalBlockedNumbers,
            appliedWhitelistCount = appliedWhitelistCount,
            enabledRulesCount = enabledRulesCount
        )
    }

    fun evaluateNumber(raw: String, snapshot: BlockingSnapshot): NumberCheckResult {
        val e164 = VnPhoneParser.normalizeSingleNumber(raw)
            ?: return NumberCheckResult.Invalid(
                "Số điện thoại không hợp lệ. Nhập số Việt Nam bắt đầu bằng 0, +84, 84 hoặc tổng đài 1800/1900."
            )

        val whitelistEntry = snapshot.whitelist.firstOrNull {
            VnPhoneParser.normalizeSingleNumber(it.rawNumber) == e164
        }
        if (whitelistEntry != null) {
            return NumberCheckResult.Whitelisted(entry = whitelistEntry, normalizedE164 = e164)
        }

        val plan = buildPlan(snapshot)
        if (!contains(e164, plan.effectiveRanges)) {
            return NumberCheckResult.Allowed(normalizedE164 = e164)
        }

        val matchingRules = snapshot.rules.filter { rule ->
            if (!rule.isEnabled) return@filter false
            val parsed = VnPhoneParser.parseRule(rule)
            val range = parsed.range
            parsed.isValid && range != null && e164 >= range.start && e164 <= range.end
        }

        return NumberCheckResult.Blocked(
            matchingRules = matchingRules,
            normalizedE164 = e164
        )
    }

    private fun contains(target: Long, sortedRanges: List<PhoneRange>): Boolean {
        var low = 0
        var high = sortedRanges.size - 1
        while (low <= high) {
            val mid = low + (high - low) / 2
            val range = sortedRanges[mid]
            when {
                target < range.start -> high = mid - 1
                target > range.end -> low = mid + 1
                else -> return true
            }
        }
        return false
    }
}
