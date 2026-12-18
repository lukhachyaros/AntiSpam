package com.vnspamshield.android

import android.Manifest
import android.app.Application
import android.app.NotificationManager
import android.content.Intent
import android.net.Uri
import android.telecom.Call
import android.telecom.CallScreeningService
import androidx.test.core.app.ApplicationProvider
import com.vnspamshield.android.data.ShieldRepository
import com.vnspamshield.android.data.SnapshotJsonCodec
import com.vnspamshield.android.engine.RangeEngine
import com.vnspamshield.android.engine.VnPhoneParser
import com.vnspamshield.android.model.BlockedCallRecord
import com.vnspamshield.android.model.BlockingSnapshot
import com.vnspamshield.android.model.NumberCheckResult
import com.vnspamshield.android.model.PrefixRule
import com.vnspamshield.android.model.ShieldSettings
import com.vnspamshield.android.model.WhitelistEntry
import com.vnspamshield.android.screening.ScreeningRoleHelper
import com.vnspamshield.android.screening.VnCallScreeningService
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows
import org.robolectric.annotation.Config
import java.io.File

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class CallScreeningAndRepoTest {

    private fun appContext(): Application = ApplicationProvider.getApplicationContext<Application>()

    @Test
    fun bundledDefaultRulesJsonDecodesAndRoundTripsCleanly() {
        val context = appContext()
        val rawJson = context.assets.open("default_rules.json")
            .bufferedReader(Charsets.UTF_8)
            .use { it.readText() }

        val decoded = SnapshotJsonCodec.decodeSnapshot(rawJson)
        assertEquals(1, decoded.schemaVersion)
        assertEquals(3, decoded.revision)
        assertEquals("2026-12-17T01:00:00Z", decoded.updatedAt)
        assertEquals(460_000, decoded.maxEntriesPerShard)
        assertTrue(decoded.whitelist.isEmpty())
        assertEquals(5, decoded.rules.size)
        assertTrue(decoded.rules.all { it.isEnabled })
        assertEquals(
            listOf("02489", "02889", "025889", "02883", "02499"),
            decoded.rules.map { it.rawInput }
        )

        val reEncoded = SnapshotJsonCodec.encodeSnapshot(decoded)
        val reDecoded = SnapshotJsonCodec.decodeSnapshot(reEncoded)
        assertEquals(decoded, reDecoded)

        // Verify custom rule length + whitelist entries also survive JSON round-trip intact.
        val customSnapshot = BlockingSnapshot(
            schemaVersion = 1,
            revision = 7,
            updatedAt = "2026-12-18T02:00:00Z",
            maxEntriesPerShard = 1_500_000,
            rules = listOf(
                PrefixRule(
                    id = "11111111-1111-4111-8111-111111111111",
                    rawInput = "02473",
                    note = "VoIP \"Test\"\nLine 2",
                    isEnabled = true,
                    customDomesticLength = 11,
                    createdAt = "2026-12-18T01:00:00Z"
                )
            ),
            whitelist = listOf(
                WhitelistEntry(
                    id = "22222222-2222-4222-8222-222222222222",
                    rawNumber = "02473000001",
                    note = "Hotline ngân hàng"
                )
            )
        )
        val customEncoded = SnapshotJsonCodec.encodeSnapshot(customSnapshot)
        val customDecoded = SnapshotJsonCodec.decodeSnapshot(customEncoded)
        assertEquals(customSnapshot, customDecoded)
    }

    @Test
    fun bundledPresetsJsonDecodesAll19ValidPresets() {
        val context = appContext()
        val rawPresets = context.assets.open("vn_spam_presets.json")
            .bufferedReader(Charsets.UTF_8)
            .use { it.readText() }

        val presets = SnapshotJsonCodec.decodePresets(rawPresets)
        assertEquals(19, presets.size)
        assertEquals(5, presets.count { it.isBaseline })

        val broadPreset = presets.firstOrNull { it.prefix == "059" }
        assertNotNull(broadPreset)
        assertEquals("broad_warning", broadPreset?.riskLevel)
        assertEquals(10_000_000L, broadPreset?.estimatedCount)

        for (preset in presets) {
            val parsed = VnPhoneParser.parsePrefix(preset.prefix, customDomesticLength = preset.domesticLength)
            assertTrue("Preset ${preset.id} should parse validly", parsed.isValid)
            assertEquals(preset.estimatedCount, parsed.range?.count)
        }
    }

    @Test
    fun snapshotJsonCodecRejectsMalformedSnapshotsWithClearException() {
        val badPayloads = listOf(
            "",
            "[]",
            "{not valid json",
            """{"schemaVersion":2,"revision":1,"updatedAt":"2026-12-18T00:00:00Z","maxEntriesPerShard":460000,"rules":[],"whitelist":[]}""",
            """{"schemaVersion":1,"revision":1,"updatedAt":"invalid-date","maxEntriesPerShard":460000,"rules":[],"whitelist":[]}""",
            """{"schemaVersion":1,"revision":1,"updatedAt":"2026-12-18T00:00:00Z","maxEntriesPerShard":460000,"whitelist":[]}"""
        )

        for (payload in badPayloads) {
            try {
                SnapshotJsonCodec.decodeSnapshot(payload)
                fail("Expected IllegalArgumentException for payload: $payload")
            } catch (expected: IllegalArgumentException) {
                assertFalse(expected.message.isNullOrBlank())
            }
        }
    }

    @Test
    fun repositoryDefaultStateRuleManagementAndWhitelistTransitions() {
        val context = appContext()
        val repo = ShieldRepository.getInstance(context)
        assertSame(repo, ShieldRepository.getInstance(context))

        // Default state: 5 rules -> 4,100,000 numbers, 19 presets.
        assertEquals(5, repo.currentSnapshot().rules.size)
        assertEquals(19, repo.presets.size)
        assertEquals(4_100_000L, RangeEngine.buildPlan(repo.currentSnapshot()).totalBlockedNumbers)

        // addRule: valid, invalid, duplicate error.
        assertNull(repo.addRule("02473", "VoIP Hà Nội"))
        assertEquals(6, repo.currentSnapshot().rules.size)
        assertEquals(5_100_000L, RangeEngine.buildPlan(repo.currentSnapshot()).totalBlockedNumbers)

        val invalidRuleErr = repo.addRule("02", "Too short")
        assertNotNull(invalidRuleErr)

        val dupRuleErr = repo.addRule("+84 24 89", "Duplicate 02489")
        assertNotNull(dupRuleErr)
        assertEquals(6, repo.currentSnapshot().rules.size)

        // addBulkRules & addPreset.
        val (addedCount, skippedCount, invalidTokens) = repo.addBulkRules("024730, 02489, bad-token, 028730")
        assertEquals(2, addedCount)
        assertEquals(1, skippedCount)
        assertEquals(listOf("bad-token"), invalidTokens)

        val baselinePreset = repo.presets.first { it.prefix == "02489" }
        assertFalse(repo.addPreset(baselinePreset))
        val newPreset = repo.presets.first { it.prefix == "024710" }
        assertTrue(repo.addPreset(newPreset))
        assertFalse(repo.addPreset(newPreset))

        // Reset restores exact 5 default rules.
        repo.resetToDefaults()
        assertEquals(5, repo.currentSnapshot().rules.size)
        assertEquals(4_100_000L, RangeEngine.buildPlan(repo.currentSnapshot()).totalBlockedNumbers)

        // addWhitelist immediately flips evaluateIncomingNumber from Blocked -> Whitelisted.
        val beforeCheck = repo.evaluateIncomingNumber("02489123456")
        assertTrue("Expected Blocked before whitelist, got $beforeCheck", beforeCheck is NumberCheckResult.Blocked)

        assertNull(repo.addWhitelist("02489123456", "Tổng đài hỗ trợ"))
        val afterWhitelist = repo.evaluateIncomingNumber("02489123456")
        assertTrue(
            "Expected Whitelisted immediately after addWhitelist, got $afterWhitelist",
            afterWhitelist is NumberCheckResult.Whitelisted
        )
        assertEquals(842_489_123_456L, (afterWhitelist as NumberCheckResult.Whitelisted).normalizedE164)

        val e164WhitelistCheck = repo.evaluateIncomingNumber("+84 24 8912 3456")
        assertTrue(e164WhitelistCheck is NumberCheckResult.Whitelisted)

        // Duplicate & invalid whitelist errors.
        assertNotNull(repo.addWhitelist("+842489123456", "Duplicate"))
        assertNotNull(repo.addWhitelist("not-a-phone", "Invalid"))

        // Removing whitelist restores Blocked.
        val entryId = repo.currentSnapshot().whitelist.first().id
        repo.deleteWhitelist(entryId)
        assertTrue(repo.evaluateIncomingNumber("02489123456") is NumberCheckResult.Blocked)

        // Toggle rule off -> Allowed, toggle back on -> Blocked.
        val rule02489 = repo.currentSnapshot().rules.first { it.rawInput == "02489" }
        repo.toggleRule(rule02489.id)
        assertTrue(repo.evaluateIncomingNumber("02489123456") is NumberCheckResult.Allowed)
        repo.toggleRule(rule02489.id)
        assertTrue(repo.evaluateIncomingNumber("02489123456") is NumberCheckResult.Blocked)
    }

    @Test
    fun repositoryImportExportJsonHistoryCappingAndSettingsPersistence() {
        val context = appContext()
        val repo = ShieldRepository.getInstance(context)
        val initialSnapshot = repo.currentSnapshot()

        // Invalid JSON import recovers cleanly without corrupting current snapshot.
        assertNotNull(repo.importJsonString(""))
        assertNotNull(repo.importJsonString("{corrupted"))
        val badRuleJson = """
            {
              "schemaVersion": 1,
              "revision": 10,
              "updatedAt": "2026-12-18T01:00:00Z",
              "maxEntriesPerShard": 460000,
              "rules": [{"rawInput": "02", "isEnabled": true}],
              "whitelist": []
            }
        """.trimIndent()
        assertNotNull(repo.importJsonString(badRuleJson))
        assertEquals(initialSnapshot, repo.currentSnapshot())

        // Valid JSON import updates snapshot & bumps revision.
        val validImport = SnapshotJsonCodec.encodeSnapshot(
            BlockingSnapshot(
                schemaVersion = 1,
                revision = 9,
                updatedAt = "2026-12-18T01:30:00Z",
                maxEntriesPerShard = 500_000,
                rules = listOf(PrefixRule(rawInput = "024730", note = "Imported VoIP")),
                whitelist = listOf(WhitelistEntry(rawNumber = "02473000001", note = "Allowed VIP"))
            )
        )
        assertNull(repo.importJsonString(validImport))
        assertEquals(1, repo.currentSnapshot().rules.size)
        assertTrue(repo.currentSnapshot().revision >= 10)
        assertTrue(repo.evaluateIncomingNumber("02473000001") is NumberCheckResult.Whitelisted)
        assertTrue(repo.evaluateIncomingNumber("02473000002") is NumberCheckResult.Blocked)

        val exported = repo.exportJsonString()
        val decodedExport = SnapshotJsonCodec.decodeSnapshot(exported)
        assertEquals(repo.currentSnapshot(), decodedExport)

        // Blocked call history: newest-first ordering, capped at 200 entries, persisted & clearable.
        for (i in 1..205) {
            repo.recordBlockedCall(
                BlockedCallRecord(
                    id = "rec-$i",
                    rawNumber = "02473000${i.toString().padStart(3, '0')}",
                    formattedE164 = "+84 24 7300 0${i.toString().padStart(3, '0')}",
                    matchedRuleSummary = "024730",
                    blockedAtIso = "2026-12-18T02:00:00Z"
                )
            )
        }

        val history = repo.blockedHistoryFlow.value
        assertEquals(ShieldRepository.MAX_BLOCKED_HISTORY_ENTRIES, history.size)
        assertEquals("rec-205", history.first().id)
        assertEquals("rec-6", history.last().id)

        val persistedHistoryFile = File(context.filesDir, "blocked_history.json")
        assertTrue(persistedHistoryFile.isFile)
        val decodedHistory = SnapshotJsonCodec.decodeBlockedHistory(persistedHistoryFile.readText(Charsets.UTF_8))
        assertEquals(history, decodedHistory)

        repo.clearBlockedHistory()
        assertTrue(repo.blockedHistoryFlow.value.isEmpty())

        // Settings update & persistence.
        val updatedSettings = ShieldSettings(notifyOnBlock = false, keepInSystemCallLog = false)
        repo.updateSettings(updatedSettings)
        assertEquals(updatedSettings, repo.currentSettings())
        assertEquals(updatedSettings, repo.settingsFlow.value)

        val persistedSettingsFile = File(context.filesDir, "shield_settings.json")
        assertTrue(persistedSettingsFile.isFile)
        assertEquals(
            updatedSettings,
            SnapshotJsonCodec.decodeSettings(persistedSettingsFile.readText(Charsets.UTF_8))
        )
    }

    @Test
    fun callScreeningServiceLifecycleIncomingOutgoingNullHandleAndNotifications() {
        val context = appContext()
        val repo = ShieldRepository.getInstance(context)
        repo.resetToDefaults()
        repo.clearBlockedHistory()

        val controller = Robolectric.buildService(VnCallScreeningService::class.java).create()
        val service = controller.get()

        // Binding via CallScreeningService.SERVICE_INTERFACE should succeed cleanly.
        val binder = service.onBind(Intent(CallScreeningService.SERVICE_INTERFACE))
        assertNotNull(binder)

        // 1. Incoming spam call with keepInSystemCallLog = true -> disallow & reject, skipLog = false.
        repo.updateSettings(ShieldSettings(notifyOnBlock = true, keepInSystemCallLog = true))
        val incomingBlocked = service.evaluateScreeningDecision(
            callDirection = Call.Details.DIRECTION_INCOMING,
            handle = Uri.fromParts("tel", "02489123456", null),
            repository = repo
        )
        assertTrue(incomingBlocked.response.disallowCall)
        assertTrue(incomingBlocked.response.rejectCall)
        assertTrue(incomingBlocked.response.skipNotification)
        assertFalse(incomingBlocked.response.skipCallLog)
        assertNotNull(incomingBlocked.blockedResult)
        assertTrue(incomingBlocked.notifyOnBlock)

        // 2. keepInSystemCallLog = false -> skipCallLog = true.
        repo.updateSettings(ShieldSettings(notifyOnBlock = true, keepInSystemCallLog = false))
        val incomingSkipLog = service.evaluateScreeningDecision(
            callDirection = Call.Details.DIRECTION_INCOMING,
            handle = Uri.fromParts("tel", "+84 24 8912 3456", null),
            repository = repo
        )
        assertTrue(incomingSkipLog.response.disallowCall)
        assertTrue(incomingSkipLog.response.rejectCall)
        assertTrue(incomingSkipLog.response.skipCallLog)

        // 3. Outgoing call to a blocked prefix MUST NOT be blocked.
        val outgoing = service.evaluateScreeningDecision(
            callDirection = Call.Details.DIRECTION_OUTGOING,
            handle = Uri.fromParts("tel", "02489123456", null),
            repository = repo
        )
        assertFalse(outgoing.response.disallowCall)
        assertFalse(outgoing.response.rejectCall)
        assertNull(outgoing.blockedResult)

        // 4. Unknown direction, null handle, blank tel, and non-tel SIP URI all fail open safely.
        val safeAllowInputs = listOf(
            Call.Details.DIRECTION_UNKNOWN to Uri.fromParts("tel", "02489123456", null),
            Call.Details.DIRECTION_INCOMING to null,
            Call.Details.DIRECTION_INCOMING to Uri.parse("tel:"),
            Call.Details.DIRECTION_INCOMING to Uri.parse("sip:02489123456@example.com"),
            Call.Details.DIRECTION_INCOMING to Uri.fromParts("tel", "0901234567", null)
        )
        for ((direction, handle) in safeAllowInputs) {
            val decision = service.evaluateScreeningDecision(
                callDirection = direction,
                handle = handle,
                repository = repo
            )
            assertFalse("Expected disallowCall=false for $direction / $handle", decision.response.disallowCall)
            assertFalse("Expected rejectCall=false for $direction / $handle", decision.response.rejectCall)
            assertNull(decision.blockedResult)
        }

        // 5. Whitelisted incoming number is allowed immediately.
        assertNull(repo.addWhitelist("02489123456", "VIP"))
        val whitelistedDecision = service.evaluateScreeningDecision(
            callDirection = Call.Details.DIRECTION_INCOMING,
            handle = Uri.fromParts("tel", "02489123456", null),
            repository = repo
        )
        assertFalse(whitelistedDecision.response.disallowCall)
        assertNull(whitelistedDecision.blockedResult)

        // 6. Recording blocked call + notification safety WITHOUT POST_NOTIFICATIONS granted.
        val blockedResult = incomingBlocked.blockedResult!!
        service.recordAndNotifyBlockedCall(
            rawNumber = incomingBlocked.rawNumber,
            blocked = blockedResult,
            notifyOnBlock = true,
            repository = repo
        )
        assertEquals(1, repo.blockedHistoryFlow.value.size)
        assertEquals("+84 24 8912 3456", repo.blockedHistoryFlow.value.first().formattedE164)
        assertTrue(repo.blockedHistoryFlow.value.first().matchedRuleSummary.contains("02489"))

        // Multi-rule match summary check (using non-whitelisted 02489199999).
        assertNull(repo.addRule("024891", "Sub-prefix"))
        val multiMatch = service.evaluateScreeningDecision(
            callDirection = Call.Details.DIRECTION_INCOMING,
            handle = Uri.fromParts("tel", "02489199999", null),
            repository = repo
        )
        assertNotNull(multiMatch.blockedResult)
        service.recordAndNotifyBlockedCall(
            rawNumber = multiMatch.rawNumber,
            blocked = multiMatch.blockedResult!!,
            notifyOnBlock = false,
            repository = repo
        )
        assertEquals(2, repo.blockedHistoryFlow.value.size)
        assertTrue(repo.blockedHistoryFlow.value.first().matchedRuleSummary.contains("024891"))
        assertTrue(repo.blockedHistoryFlow.value.first().matchedRuleSummary.contains("02489"))

        val notificationManager = checkNotNull(context.getSystemService(NotificationManager::class.java))
        val shadowNotificationManager = Shadows.shadowOf(notificationManager)
        assertEquals(0, shadowNotificationManager.allNotifications.size)

        // 7. Grant POST_NOTIFICATIONS and verify notification channel & notification post cleanly.
        Shadows.shadowOf(context).grantPermissions(Manifest.permission.POST_NOTIFICATIONS)
        service.postBlockedNotification(
            formattedE164 = "+84 24 8912 3456",
            matchedRuleSummary = "02489"
        )
        assertTrue(shadowNotificationManager.allNotifications.size >= 1)
        assertNotNull(notificationManager.getNotificationChannel(VnCallScreeningService.BLOCKED_CHANNEL_ID))

        // 8. ScreeningRoleHelper should execute safely without crashing on Robolectric API 34.
        ScreeningRoleHelper.isCallScreeningRoleAvailable(context)
        assertFalse(ScreeningRoleHelper.isCallScreeningRoleHeld(context))
        ScreeningRoleHelper.createRequestRoleIntent(context)
        ScreeningRoleHelper.openFallbackDefaultAppsSettings(context)
    }
}
