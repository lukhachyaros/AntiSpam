package com.vnspamshield.android.model

import java.util.UUID

data class PrefixRule(
    val id: String = UUID.randomUUID().toString(),
    val rawInput: String,
    val note: String = "",
    val isEnabled: Boolean = true,
    val customDomesticLength: Int? = null,
    val createdAt: String = "2026-12-18T00:00:00Z"
)

data class WhitelistEntry(
    val id: String = UUID.randomUUID().toString(),
    val rawNumber: String,
    val note: String = ""
)

data class BlockingSnapshot(
    val schemaVersion: Int = 1,
    val revision: Int = 1,
    val updatedAt: String = "2026-12-18T00:00:00Z",
    val maxEntriesPerShard: Int = 460_000,
    val rules: List<PrefixRule> = emptyList(),
    val whitelist: List<WhitelistEntry> = emptyList()
) {
    companion object {
        fun empty(): BlockingSnapshot = BlockingSnapshot(
            schemaVersion = 1,
            revision = 0,
            updatedAt = "1970-01-01T00:00:00Z",
            maxEntriesPerShard = 460_000,
            rules = emptyList(),
            whitelist = emptyList()
        )
    }
}

data class PhoneRange(
    val start: Long,
    val end: Long
) {
    val count: Long
        get() = if (end >= start) (end - start + 1L) else 0L
}

data class ParsedPrefixResult(
    val isValid: Boolean,
    val normalizedPrefix: String,
    val domesticPattern: String,
    val e164Preview: String,
    val regionLabel: String,
    val totalDomesticDigits: Int,
    val range: PhoneRange?,
    val errorMessage: String?
)

data class EnginePlan(
    val effectiveRanges: List<PhoneRange>,
    val totalBlockedNumbers: Long,
    val appliedWhitelistCount: Int,
    val enabledRulesCount: Int
)

sealed class NumberCheckResult {
    data class Invalid(val message: String) : NumberCheckResult()
    data class Whitelisted(val entry: WhitelistEntry, val normalizedE164: Long) : NumberCheckResult()
    data class Blocked(val matchingRules: List<PrefixRule>, val normalizedE164: Long) : NumberCheckResult()
    data class Allowed(val normalizedE164: Long) : NumberCheckResult()
}

data class SpamPreset(
    val id: String,
    val prefix: String,
    val category: String,
    val region: String,
    val title: String,
    val domesticLength: Int,
    val estimatedCount: Long,
    val riskLevel: String,
    val isBaseline: Boolean,
    val description: String
)

data class BlockedCallRecord(
    val id: String = UUID.randomUUID().toString(),
    val rawNumber: String,
    val formattedE164: String,
    val matchedRuleSummary: String,
    val blockedAtIso: String
)

data class ShieldSettings(
    val notifyOnBlock: Boolean = true,
    val keepInSystemCallLog: Boolean = true
)
