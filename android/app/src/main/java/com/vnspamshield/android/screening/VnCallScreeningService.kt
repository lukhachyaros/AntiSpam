package com.vnspamshield.android.screening

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.telecom.Call
import android.telecom.CallScreeningService
import android.telecom.PhoneAccount
import androidx.annotation.VisibleForTesting
import androidx.core.content.ContextCompat
import com.vnspamshield.android.R
import com.vnspamshield.android.data.ShieldRepository
import com.vnspamshield.android.engine.VnPhoneParser
import com.vnspamshield.android.model.BlockedCallRecord
import com.vnspamshield.android.model.NumberCheckResult
import com.vnspamshield.android.model.PrefixRule
import java.time.Instant
import java.time.temporal.ChronoUnit
import java.util.concurrent.atomic.AtomicInteger

/**
 * Offline Android [CallScreeningService] that evaluates incoming call handles against
 * [ShieldRepository] rules and whitelist in memory before Telecom rings the device.
 */
class VnCallScreeningService : CallScreeningService() {

    @VisibleForTesting
    internal data class ScreeningDecision(
        val response: CallResponse,
        val blockedResult: NumberCheckResult.Blocked?,
        val rawNumber: String,
        val notifyOnBlock: Boolean
    )

    override fun onScreenCall(callDetails: Call.Details) {
        var decision: ScreeningDecision? = null
        var response = CallResponse.Builder().build()

        try {
            val evaluated = evaluateScreeningDecision(
                callDirection = callDetails.callDirection,
                handle = callDetails.handle
            )
            decision = evaluated
            response = evaluated.response
        } catch (_: Throwable) {
            // Fail open: Telecom must always receive a fast allow response if anything unexpected occurs.
            decision = null
            response = CallResponse.Builder().build()
        } finally {
            try {
                respondToCall(callDetails, response)
            } catch (_: Throwable) {
                // Guard against binder or test-harness exceptions after Telecom tears down the call.
            }
        }

        val blocked = decision?.blockedResult ?: return
        recordAndNotifyBlockedCall(
            rawNumber = decision.rawNumber,
            blocked = blocked,
            notifyOnBlock = decision.notifyOnBlock
        )
    }

    @VisibleForTesting
    internal fun evaluateScreeningDecision(
        callDirection: Int,
        handle: Uri?,
        repository: ShieldRepository = ShieldRepository.getInstance(applicationContext)
    ): ScreeningDecision {
        val allowResponse = CallResponse.Builder().build()

        // Never block outgoing or unknown-direction calls.
        if (callDirection != Call.Details.DIRECTION_INCOMING) {
            return ScreeningDecision(
                response = allowResponse,
                blockedResult = null,
                rawNumber = "",
                notifyOnBlock = false
            )
        }

        // Treat missing, private, restricted, or non-tel (e.g. SIP/voicemail) handles as allowed.
        if (handle == null || !PhoneAccount.SCHEME_TEL.equals(handle.scheme, ignoreCase = true)) {
            return ScreeningDecision(
                response = allowResponse,
                blockedResult = null,
                rawNumber = "",
                notifyOnBlock = false
            )
        }

        val rawNumber = handle.schemeSpecificPart
            ?.substringBefore(';')
            ?.trim()
            .orEmpty()
        if (rawNumber.isEmpty()) {
            return ScreeningDecision(
                response = allowResponse,
                blockedResult = null,
                rawNumber = "",
                notifyOnBlock = false
            )
        }

        val settings = repository.currentSettings()
        return when (val checkResult = repository.evaluateIncomingNumber(rawNumber)) {
            is NumberCheckResult.Blocked -> {
                val blockResponse = CallResponse.Builder()
                    .setDisallowCall(true)
                    .setRejectCall(true)
                    .setSkipNotification(true)
                    .setSkipCallLog(!settings.keepInSystemCallLog)
                    .build()
                ScreeningDecision(
                    response = blockResponse,
                    blockedResult = checkResult,
                    rawNumber = rawNumber,
                    notifyOnBlock = settings.notifyOnBlock
                )
            }

            is NumberCheckResult.Allowed,
            is NumberCheckResult.Whitelisted,
            is NumberCheckResult.Invalid -> {
                ScreeningDecision(
                    response = allowResponse,
                    blockedResult = null,
                    rawNumber = rawNumber,
                    notifyOnBlock = false
                )
            }
        }
    }

    @VisibleForTesting
    internal fun recordAndNotifyBlockedCall(
        rawNumber: String,
        blocked: NumberCheckResult.Blocked,
        notifyOnBlock: Boolean,
        repository: ShieldRepository = ShieldRepository.getInstance(applicationContext)
    ) {
        val formattedE164 = try {
            VnPhoneParser.formatE164Display(blocked.normalizedE164)
        } catch (_: Throwable) {
            "+${blocked.normalizedE164}"
        }
        val matchedSummary = formatMatchedRuleSummary(blocked.matchingRules)
        val blockedAtIso = Instant.now().truncatedTo(ChronoUnit.SECONDS).toString()

        try {
            repository.recordBlockedCall(
                BlockedCallRecord(
                    rawNumber = rawNumber,
                    formattedE164 = formattedE164,
                    matchedRuleSummary = matchedSummary,
                    blockedAtIso = blockedAtIso
                )
            )
        } catch (_: Throwable) {
            // Telemetry persistence failure must never affect screening stability.
        }

        if (notifyOnBlock) {
            postBlockedNotification(
                formattedE164 = formattedE164,
                matchedRuleSummary = matchedSummary
            )
        }
    }

    @VisibleForTesting
    internal fun postBlockedNotification(
        formattedE164: String,
        matchedRuleSummary: String
    ) {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
                ContextCompat.checkSelfPermission(
                    this,
                    Manifest.permission.POST_NOTIFICATIONS
                ) != PackageManager.PERMISSION_GRANTED
            ) {
                return
            }

            val notificationManager = getSystemService(NotificationManager::class.java) ?: return
            if (!notificationManager.areNotificationsEnabled()) {
                return
            }

            val channelName = runCatching {
                getString(R.string.notification_channel_blocked_name)
            }.getOrDefault(BLOCKED_CHANNEL_NAME)

            val channelDescription = runCatching {
                getString(R.string.notification_channel_blocked_desc)
            }.getOrDefault(BLOCKED_CHANNEL_DESC)

            val channel = NotificationChannel(
                BLOCKED_CHANNEL_ID,
                channelName,
                NotificationManager.IMPORTANCE_LOW
            ).apply {
                description = channelDescription
                setShowBadge(false)
            }
            notificationManager.createNotificationChannel(channel)

            val launchIntent = packageManager?.getLaunchIntentForPackage(packageName)?.apply {
                flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
            }
            val contentIntent = launchIntent?.let { intent ->
                PendingIntent.getActivity(
                    this,
                    0,
                    intent,
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
                )
            }

            val notification = Notification.Builder(this, BLOCKED_CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_shield_stat)
                .setContentTitle("Đã chặn cuộc gọi rác")
                .setContentText("$formattedE164 · $matchedRuleSummary")
                .setStyle(
                    Notification.BigTextStyle()
                        .bigText("Đã tự động từ chối $formattedE164\nĐầu số khớp: $matchedRuleSummary")
                )
                .setAutoCancel(true)
                .setOnlyAlertOnce(true)
                .setShowWhen(true)
                .setCategory(Notification.CATEGORY_STATUS)
                .apply {
                    if (contentIntent != null) {
                        setContentIntent(contentIntent)
                    }
                }
                .build()

            val notificationId = NOTIFICATION_ID_BASE +
                (notificationSeq.getAndIncrement() and (MAX_RECENT_NOTIFICATIONS - 1))
            notificationManager.notify(notificationId, notification)
        } catch (_: SecurityException) {
            // POST_NOTIFICATIONS denied or revoked on Android 13+; ignore safely.
        } catch (_: Throwable) {
            // Notification errors must never crash CallScreeningService.
        }
    }

    companion object {
        const val BLOCKED_CHANNEL_ID = "vnspam_blocked"
        const val BLOCKED_CHANNEL_NAME = "Cuộc gọi rác đã chặn"
        private const val BLOCKED_CHANNEL_DESC =
            "Thông báo im lặng khi VNSpamShield tự động chặn cuộc gọi từ đầu số rác"
        private const val NOTIFICATION_ID_BASE = 2489
        private const val MAX_RECENT_NOTIFICATIONS = 8
        private val notificationSeq = AtomicInteger(0)

        internal fun formatMatchedRuleSummary(matchingRules: List<PrefixRule>): String {
            if (matchingRules.isEmpty()) return "Khớp đầu số chặn"
            if (matchingRules.size == 1) {
                val rule = matchingRules[0]
                return if (rule.note.isNotBlank()) {
                    "${rule.rawInput} (${rule.note})"
                } else {
                    rule.rawInput
                }
            }
            return matchingRules.joinToString(", ") { it.rawInput }
        }
    }
}
