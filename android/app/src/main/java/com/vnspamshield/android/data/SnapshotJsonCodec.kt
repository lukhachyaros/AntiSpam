package com.vnspamshield.android.data

import com.vnspamshield.android.model.BlockedCallRecord
import com.vnspamshield.android.model.BlockingSnapshot
import com.vnspamshield.android.model.PrefixRule
import com.vnspamshield.android.model.ShieldSettings
import com.vnspamshield.android.model.SpamPreset
import com.vnspamshield.android.model.WhitelistEntry
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject
import org.json.JSONTokener
import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.time.format.DateTimeParseException
import java.util.Locale
import java.util.UUID

/**
 * Codec chuyển đổi JSON cho cấu hình chặn cuộc gọi, danh sách gợi ý, nhật ký chặn và cài đặt,
 * tương thích hoàn toàn với định dạng iOS `Config/default_rules.json` và `Config/vn_spam_presets.json`.
 */
object SnapshotJsonCodec {

    private val utcIsoFormatter: DateTimeFormatter =
        DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US)
            .withZone(ZoneOffset.UTC)

    /**
     * Trả về chuỗi thời gian UTC chuẩn RFC3339 không chứa mili-giây (`YYYY-MM-DDTHH:MM:SSZ`).
     */
    fun currentUtcIso(): String = utcIsoFormatter.format(Instant.now())

    /**
     * Giải mã JSON cấu hình [BlockingSnapshot] và kiểm tra chặt chẽ các trường bắt buộc.
     *
     * @throws IllegalArgumentException nếu JSON lỗi cú pháp, sai phiên bản hoặc thiếu trường bắt buộc.
     */
    fun decodeSnapshot(jsonString: String): BlockingSnapshot {
        val root = parseJsonObjectStrict(jsonString, "JSON cấu hình không hợp lệ")

        val schemaVersion = requireStrictInt(root, "schemaVersion", "cấu hình")
        if (schemaVersion != 1) {
            throw IllegalArgumentException(
                "Phiên bản cấu hình không được hỗ trợ (yêu cầu schemaVersion = 1, nhận được: $schemaVersion)."
            )
        }

        val revision = requireStrictInt(root, "revision", "cấu hình")
        if (revision < 0) {
            throw IllegalArgumentException("Trường 'revision' phải là số nguyên không âm.")
        }

        val updatedAt = requireIso8601Field(root, "updatedAt", "cấu hình")
        val maxEntriesPerShard = requireStrictInt(root, "maxEntriesPerShard", "cấu hình")
        if (maxEntriesPerShard <= 0) {
            throw IllegalArgumentException("Trường 'maxEntriesPerShard' phải lớn hơn 0.")
        }

        val rulesArray = requireJsonArray(root, "rules", "cấu hình")
        val whitelistArray = requireJsonArray(root, "whitelist", "cấu hình")

        val rules = buildList(rulesArray.length()) {
            for (index in 0 until rulesArray.length()) {
                val obj = rulesArray.opt(index) as? JSONObject
                    ?: throw IllegalArgumentException("Phần tử rules[$index] phải là đối tượng JSON.")
                add(decodePrefixRule(obj, index, fallbackCreatedAt = updatedAt))
            }
        }

        val whitelist = buildList(whitelistArray.length()) {
            for (index in 0 until whitelistArray.length()) {
                val obj = whitelistArray.opt(index) as? JSONObject
                    ?: throw IllegalArgumentException("Phần tử whitelist[$index] phải là đối tượng JSON.")
                add(decodeWhitelistEntry(obj, index))
            }
        }

        return BlockingSnapshot(
            schemaVersion = schemaVersion,
            revision = revision,
            updatedAt = updatedAt,
            maxEntriesPerShard = maxEntriesPerShard,
            rules = rules,
            whitelist = whitelist,
        )
    }

    /**
     * Mã hóa [BlockingSnapshot] thành chuỗi JSON UTF-8 thụt lề 2 dấu cách,
     * giữ nguyên thứ tự khóa tương thích với `Config/default_rules.json`.
     */
    fun encodeSnapshot(snapshot: BlockingSnapshot): String = buildString {
        append("{\n")
        appendField("schemaVersion", 2); append(snapshot.schemaVersion); append(",\n")
        appendField("revision", 2); append(snapshot.revision); append(",\n")
        appendField("updatedAt", 2); appendJsonString(snapshot.updatedAt); append(",\n")
        appendField("maxEntriesPerShard", 2); append(snapshot.maxEntriesPerShard); append(",\n")

        appendField("rules", 2)
        if (snapshot.rules.isEmpty()) {
            append("[],\n")
        } else {
            append("[\n")
            snapshot.rules.forEachIndexed { idx, rule ->
                appendIndent(4); append("{\n")
                appendField("id", 6); appendJsonString(rule.id); append(",\n")
                appendField("rawInput", 6); appendJsonString(rule.rawInput); append(",\n")
                appendField("note", 6); appendJsonString(rule.note); append(",\n")
                appendField("isEnabled", 6); append(rule.isEnabled); append(",\n")
                if (rule.customDomesticLength != null) {
                    appendField("customDomesticLength", 6); append(rule.customDomesticLength); append(",\n")
                }
                appendField("createdAt", 6); appendJsonString(rule.createdAt); append('\n')
                appendIndent(4); append("}")
                if (idx < snapshot.rules.lastIndex) append(',')
                append('\n')
            }
            appendIndent(2); append("],\n")
        }

        appendField("whitelist", 2)
        if (snapshot.whitelist.isEmpty()) {
            append("[]\n")
        } else {
            append("[\n")
            snapshot.whitelist.forEachIndexed { idx, entry ->
                appendIndent(4); append("{\n")
                appendField("id", 6); appendJsonString(entry.id); append(",\n")
                appendField("rawNumber", 6); appendJsonString(entry.rawNumber); append(",\n")
                appendField("note", 6); appendJsonString(entry.note); append('\n')
                appendIndent(4); append("}")
                if (idx < snapshot.whitelist.lastIndex) append(',')
                append('\n')
            }
            appendIndent(2); append("]\n")
        }

        append('}')
    }

    /**
     * Giải mã danh sách đầu số spam gợi ý từ `assets/vn_spam_presets.json`.
     *
     * @throws IllegalArgumentException nếu JSON không hợp lệ hoặc thiếu trường cần thiết.
     */
    fun decodePresets(jsonString: String): List<SpamPreset> {
        val root = parseJsonObjectStrict(jsonString, "JSON danh sách gợi ý không hợp lệ")
        val presetsArray = requireJsonArray(root, "presets", "danh sách gợi ý")
        return buildList(presetsArray.length()) {
            for (index in 0 until presetsArray.length()) {
                val obj = presetsArray.opt(index) as? JSONObject
                    ?: throw IllegalArgumentException("Phần tử presets[$index] phải là đối tượng JSON.")
                val ctx = "presets[$index]"
                add(
                    SpamPreset(
                        id = requireNonBlankString(obj, "id", ctx),
                        prefix = requireNonBlankString(obj, "prefix", ctx),
                        category = requireStringField(obj, "category", ctx),
                        region = requireStringField(obj, "region", ctx),
                        title = requireNonBlankString(obj, "title", ctx),
                        domesticLength = requireStrictInt(obj, "domesticLength", ctx),
                        estimatedCount = requireStrictLong(obj, "estimatedCount", ctx),
                        riskLevel = requireNonBlankString(obj, "riskLevel", ctx),
                        isBaseline = requireStrictBoolean(obj, "isBaseline", ctx),
                        description = requireStringField(obj, "description", ctx),
                    )
                )
            }
        }
    }

    /**
     * Mã hóa danh sách lịch sử cuộc gọi đã chặn thành JSON UTF-8.
     */
    fun encodeBlockedHistory(records: List<BlockedCallRecord>): String {
        if (records.isEmpty()) return "[]"
        return buildString {
            append("[\n")
            records.forEachIndexed { idx, record ->
                appendIndent(2); append("{\n")
                appendField("id", 4); appendJsonString(record.id); append(",\n")
                appendField("rawNumber", 4); appendJsonString(record.rawNumber); append(",\n")
                appendField("formattedE164", 4); appendJsonString(record.formattedE164); append(",\n")
                appendField("matchedRuleSummary", 4); appendJsonString(record.matchedRuleSummary); append(",\n")
                appendField("blockedAtIso", 4); appendJsonString(record.blockedAtIso); append('\n')
                appendIndent(2); append('}')
                if (idx < records.lastIndex) append(',')
                append('\n')
            }
            append(']')
        }
    }

    /**
     * Giải mã danh sách lịch sử cuộc gọi đã chặn từ JSON.
     *
     * @throws IllegalArgumentException nếu JSON không đúng định dạng mảng lịch sử.
     */
    fun decodeBlockedHistory(jsonString: String): List<BlockedCallRecord> {
        val array = parseJsonArrayStrict(jsonString, "JSON nhật ký cuộc gọi không hợp lệ")
        return buildList(array.length()) {
            for (index in 0 until array.length()) {
                val obj = array.opt(index) as? JSONObject
                    ?: throw IllegalArgumentException("Phần tử lịch sử [$index] phải là đối tượng JSON.")
                val ctx = "lịch sử [$index]"
                add(
                    BlockedCallRecord(
                        id = optNonBlankStringOrDefault(obj, "id", ctx) { UUID.randomUUID().toString() },
                        rawNumber = requireNonBlankString(obj, "rawNumber", ctx),
                        formattedE164 = optStringField(obj, "formattedE164", "", ctx),
                        matchedRuleSummary = optStringField(obj, "matchedRuleSummary", "", ctx),
                        blockedAtIso = requireIso8601Field(obj, "blockedAtIso", ctx),
                    )
                )
            }
        }
    }

    /**
     * Mã hóa cài đặt sàng lọc cuộc gọi [ShieldSettings] thành JSON UTF-8.
     */
    fun encodeSettings(settings: ShieldSettings): String = buildString {
        append("{\n")
        appendField("notifyOnBlock", 2); append(settings.notifyOnBlock); append(",\n")
        appendField("keepInSystemCallLog", 2); append(settings.keepInSystemCallLog); append('\n')
        append('}')
    }

    /**
     * Giải mã cài đặt sàng lọc cuộc gọi [ShieldSettings] từ JSON.
     *
     * @throws IllegalArgumentException nếu JSON không hợp lệ hoặc sai kiểu dữ liệu.
     */
    fun decodeSettings(jsonString: String): ShieldSettings {
        val root = parseJsonObjectStrict(jsonString, "JSON cài đặt không hợp lệ")
        val notifyOnBlock = optStrictBoolean(root, "notifyOnBlock", default = true, context = "cài đặt")
        val keepInSystemCallLog = optStrictBoolean(root, "keepInSystemCallLog", default = true, context = "cài đặt")
        return ShieldSettings(
            notifyOnBlock = notifyOnBlock,
            keepInSystemCallLog = keepInSystemCallLog,
        )
    }

    // --- Internal JSON parsing helpers ---

    private fun decodePrefixRule(
        obj: JSONObject,
        index: Int,
        fallbackCreatedAt: String,
    ): PrefixRule {
        val ctx = "rules[$index]"
        val rawInput = requireNonBlankString(obj, "rawInput", ctx)
        val id = optNonBlankStringOrDefault(obj, "id", ctx) { UUID.randomUUID().toString() }
        val note = optStringField(obj, "note", default = "", context = ctx)
        val isEnabled = optStrictBoolean(obj, "isEnabled", default = true, context = ctx)
        val customDomesticLength = optStrictNullableInt(obj, "customDomesticLength", ctx)
        val createdAt = if (obj.has("createdAt") && !obj.isNull("createdAt")) {
            requireIso8601Field(obj, "createdAt", ctx)
        } else {
            fallbackCreatedAt
        }
        return PrefixRule(
            id = id,
            rawInput = rawInput,
            note = note,
            isEnabled = isEnabled,
            customDomesticLength = customDomesticLength,
            createdAt = createdAt,
        )
    }

    private fun decodeWhitelistEntry(obj: JSONObject, index: Int): WhitelistEntry {
        val ctx = "whitelist[$index]"
        val rawNumber = requireNonBlankString(obj, "rawNumber", ctx)
        val id = optNonBlankStringOrDefault(obj, "id", ctx) { UUID.randomUUID().toString() }
        val note = optStringField(obj, "note", default = "", context = ctx)
        return WhitelistEntry(
            id = id,
            rawNumber = rawNumber,
            note = note,
        )
    }

    private fun parseJsonObjectStrict(jsonString: String, errorPrefix: String): JSONObject {
        val trimmed = jsonString.trim()
        if (trimmed.isEmpty()) {
            throw IllegalArgumentException("$errorPrefix: chuỗi JSON bị trống.")
        }
        try {
            val tokener = JSONTokener(trimmed)
            val value = tokener.nextValue()
            if (value !is JSONObject) {
                throw IllegalArgumentException("$errorPrefix: gốc dữ liệu phải là đối tượng JSON {...}.")
            }
            if (tokener.nextClean() != '\u0000') {
                throw IllegalArgumentException("$errorPrefix: phát hiện ký tự thừa sau đối tượng JSON.")
            }
            return value
        } catch (e: JSONException) {
            throw IllegalArgumentException("$errorPrefix: ${e.message}", e)
        }
    }

    private fun parseJsonArrayStrict(jsonString: String, errorPrefix: String): JSONArray {
        val trimmed = jsonString.trim()
        if (trimmed.isEmpty()) {
            throw IllegalArgumentException("$errorPrefix: chuỗi JSON bị trống.")
        }
        try {
            val tokener = JSONTokener(trimmed)
            val value = tokener.nextValue()
            if (value !is JSONArray) {
                throw IllegalArgumentException("$errorPrefix: gốc dữ liệu phải là mảng JSON [...].")
            }
            if (tokener.nextClean() != '\u0000') {
                throw IllegalArgumentException("$errorPrefix: phát hiện ký tự thừa sau mảng JSON.")
            }
            return value
        } catch (e: JSONException) {
            throw IllegalArgumentException("$errorPrefix: ${e.message}", e)
        }
    }

    private fun requireJsonArray(obj: JSONObject, key: String, context: String): JSONArray {
        if (!obj.has(key) || obj.isNull(key)) {
            throw IllegalArgumentException("Thiếu mảng bắt buộc '$key' trong $context.")
        }
        val value = obj.opt(key)
        return value as? JSONArray
            ?: throw IllegalArgumentException("Trường '$key' trong $context phải là mảng JSON.")
    }

    private fun requireStrictInt(obj: JSONObject, key: String, context: String): Int {
        val longVal = requireStrictLong(obj, key, context)
        if (longVal < Int.MIN_VALUE || longVal > Int.MAX_VALUE) {
            throw IllegalArgumentException("Giá trị '$key' trong $context vượt quá phạm vi số nguyên 32-bit.")
        }
        return longVal.toInt()
    }

    private fun optStrictNullableInt(obj: JSONObject, key: String, context: String): Int? {
        if (!obj.has(key) || obj.isNull(key)) {
            return null
        }
        return requireStrictInt(obj, key, context)
    }

    private fun requireStrictLong(obj: JSONObject, key: String, context: String): Long {
        if (!obj.has(key) || obj.isNull(key)) {
            throw IllegalArgumentException("Thiếu trường số nguyên bắt buộc '$key' trong $context.")
        }
        val raw = obj.opt(key)
        return when (raw) {
            is Int -> raw.toLong()
            is Long -> raw
            is Short -> raw.toLong()
            is Byte -> raw.toLong()
            else -> throw IllegalArgumentException("Trường '$key' trong $context phải là số nguyên.")
        }
    }

    private fun requireStrictBoolean(obj: JSONObject, key: String, context: String): Boolean {
        if (!obj.has(key) || obj.isNull(key)) {
            throw IllegalArgumentException("Thiếu trường boolean bắt buộc '$key' trong $context.")
        }
        val raw = obj.opt(key)
        return raw as? Boolean
            ?: throw IllegalArgumentException("Trường '$key' trong $context phải là kiểu boolean (true/false).")
    }

    private fun optStrictBoolean(
        obj: JSONObject,
        key: String,
        default: Boolean,
        context: String,
    ): Boolean {
        if (!obj.has(key) || obj.isNull(key)) {
            return default
        }
        val raw = obj.opt(key)
        return raw as? Boolean
            ?: throw IllegalArgumentException("Trường '$key' trong $context phải là kiểu boolean (true/false).")
    }

    private fun requireStringField(obj: JSONObject, key: String, context: String): String {
        if (!obj.has(key) || obj.isNull(key)) {
            throw IllegalArgumentException("Thiếu trường chuỗi bắt buộc '$key' trong $context.")
        }
        val raw = obj.opt(key)
        return raw as? String
            ?: throw IllegalArgumentException("Trường '$key' trong $context phải là chuỗi ký tự.")
    }

    private fun requireNonBlankString(obj: JSONObject, key: String, context: String): String {
        val value = requireStringField(obj, key, context)
        if (value.isBlank()) {
            throw IllegalArgumentException("Trường '$key' trong $context không được để trống.")
        }
        return value
    }

    private fun optStringField(
        obj: JSONObject,
        key: String,
        default: String,
        context: String,
    ): String {
        if (!obj.has(key) || obj.isNull(key)) {
            return default
        }
        val raw = obj.opt(key)
        return raw as? String
            ?: throw IllegalArgumentException("Trường '$key' trong $context phải là chuỗi ký tự.")
    }

    private inline fun optNonBlankStringOrDefault(
        obj: JSONObject,
        key: String,
        context: String,
        defaultProvider: () -> String,
    ): String {
        if (!obj.has(key) || obj.isNull(key)) {
            return defaultProvider()
        }
        val raw = obj.opt(key) as? String
            ?: throw IllegalArgumentException("Trường '$key' trong $context phải là chuỗi ký tự.")
        if (raw.isBlank()) {
            throw IllegalArgumentException("Trường '$key' trong $context không được để trống.")
        }
        return raw
    }

    private fun requireIso8601Field(obj: JSONObject, key: String, context: String): String {
        val value = requireNonBlankString(obj, key, context).trim()
        try {
            OffsetDateTime.parse(value)
        } catch (e: DateTimeParseException) {
            throw IllegalArgumentException(
                "Sai định dạng ngày ISO-8601 (YYYY-MM-DDTHH:MM:SSZ) ở trường '$key' trong $context.",
                e,
            )
        }
        return value
    }

    // --- Internal deterministic JSON serialization helpers ---

    private fun StringBuilder.appendIndent(spaces: Int) {
        repeat(spaces) { append(' ') }
    }

    private fun StringBuilder.appendField(name: String, spaces: Int) {
        appendIndent(spaces)
        appendJsonString(name)
        append(": ")
    }

    private fun StringBuilder.appendJsonString(value: String) {
        append('"')
        for (ch in value) {
            when (ch) {
                '"' -> append("\\\"")
                '\\' -> append("\\\\")
                '\b' -> append("\\b")
                '\u000C' -> append("\\f")
                '\n' -> append("\\n")
                '\r' -> append("\\r")
                '\t' -> append("\\t")
                else -> if (ch.code < 0x20) {
                    append("\\u")
                    append(ch.code.toString(16).padStart(4, '0'))
                } else {
                    append(ch)
                }
            }
        }
        append('"')
    }
}
