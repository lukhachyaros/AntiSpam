package com.vnspamshield.android.data

import android.content.Context
import com.vnspamshield.android.engine.RangeEngine
import com.vnspamshield.android.engine.VnPhoneParser
import com.vnspamshield.android.model.BlockedCallRecord
import com.vnspamshield.android.model.BlockingSnapshot
import com.vnspamshield.android.model.NumberCheckResult
import com.vnspamshield.android.model.PrefixRule
import com.vnspamshield.android.model.ShieldSettings
import com.vnspamshield.android.model.SpamPreset
import com.vnspamshield.android.model.WhitelistEntry
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.io.File
import java.io.FileOutputStream
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.StandardCopyOption

/**
 * Kho lưu trữ trung tâm thread-safe cho cấu hình đầu số chặn, danh sách ngoại lệ,
 * nhật ký cuộc gọi đã chặn và cài đặt ứng dụng.
 *
 * Tất cả dữ liệu được lưu cục bộ (100% offline) bằng cơ chế ghi tạm `.tmp` rồi thay thế nguyên tử
 * trong `applicationContext.filesDir`.
 */
class ShieldRepository private constructor(context: Context) {

    private val appContext: Context = context.applicationContext ?: context
    private val filesDir: File = appContext.filesDir

    private val snapshotLock = Any()
    private val historyLock = Any()
    private val settingsLock = Any()

    val presets: List<SpamPreset> = loadBundledPresets()

    private val _snapshotFlow: MutableStateFlow<BlockingSnapshot>
    val snapshotFlow: StateFlow<BlockingSnapshot>

    private val _blockedHistoryFlow: MutableStateFlow<List<BlockedCallRecord>>
    val blockedHistoryFlow: StateFlow<List<BlockedCallRecord>>

    private val _settingsFlow: MutableStateFlow<ShieldSettings>
    val settingsFlow: StateFlow<ShieldSettings>

    init {
        val initialSnapshot = loadOrInitSnapshot()
        _snapshotFlow = MutableStateFlow(initialSnapshot)
        snapshotFlow = _snapshotFlow.asStateFlow()

        val initialHistory = loadBlockedHistory()
        _blockedHistoryFlow = MutableStateFlow(initialHistory)
        blockedHistoryFlow = _blockedHistoryFlow.asStateFlow()

        val initialSettings = loadSettings()
        _settingsFlow = MutableStateFlow(initialSettings)
        settingsFlow = _settingsFlow.asStateFlow()
    }

    /** Trả về ảnh chụp cấu hình chặn hiện tại. */
    fun currentSnapshot(): BlockingSnapshot = _snapshotFlow.value

    /** Trả về cài đặt sàng lọc hiện tại. */
    fun currentSettings(): ShieldSettings = _settingsFlow.value

    /** Đánh giá một số điện thoại theo cấu hình chặn và ngoại lệ hiện hành. */
    fun evaluateIncomingNumber(rawNumber: String): NumberCheckResult =
        RangeEngine.evaluateNumber(rawNumber, currentSnapshot())

    /**
     * Thêm một đầu số chặn mới sau khi chuẩn hóa và kiểm tra trùng lặp `(normalizedPrefix, totalDomesticDigits)`.
     *
     * @return `null` nếu thêm thành công, hoặc thông báo lỗi tiếng Việt nếu không hợp lệ/trùng.
     */
    fun addRule(
        rawInput: String,
        note: String,
        customDomesticLength: Int? = null,
    ): String? {
        val parsed = VnPhoneParser.parsePrefix(rawInput, customDomesticLength = customDomesticLength)
        if (!parsed.isValid) {
            return parsed.errorMessage ?: "Đầu số không hợp lệ."
        }

        val ruleKey = parsed.normalizedPrefix to parsed.totalDomesticDigits
        val trimmedNote = note.trim()

        return synchronized(snapshotLock) {
            val current = _snapshotFlow.value
            val isDuplicate = current.rules.any { existing ->
                existingRuleKey(existing) == ruleKey
            }
            if (isDuplicate) {
                if (customDomesticLength != null) {
                    "Đầu số ${parsed.normalizedPrefix} (${parsed.totalDomesticDigits} số) đã tồn tại trong danh sách."
                } else {
                    "Đầu số ${parsed.normalizedPrefix} đã tồn tại trong danh sách."
                }
            } else {
                val nowIso = SnapshotJsonCodec.currentUtcIso()
                val newRule = PrefixRule(
                    rawInput = parsed.normalizedPrefix,
                    note = trimmedNote,
                    isEnabled = true,
                    customDomesticLength = customDomesticLength,
                    createdAt = nowIso,
                )
                val updated = current.copy(
                    revision = current.revision + 1,
                    updatedAt = nowIso,
                    rules = listOf(newRule) + current.rules,
                )
                persistSnapshotLocked(updated)
                _snapshotFlow.value = updated
                null
            }
        }
    }

    /**
     * Nhập hàng loạt nhiều đầu số cách nhau bởi dấu phẩy, chấm phẩy hoặc xuống dòng.
     *
     * @return `Triple(addedCount, skippedDuplicateCount, invalidTokens)`.
     */
    fun addBulkRules(bulkText: String): Triple<Int, Int, List<String>> {
        val tokens = VnPhoneParser.parseBulkPrefixes(bulkText)
        if (tokens.isEmpty()) {
            return Triple(0, 0, emptyList())
        }

        return synchronized(snapshotLock) {
            val current = _snapshotFlow.value
            val existingKeys = current.rules.mapNotNullTo(HashSet()) { existingRuleKey(it) }

            val nowIso = SnapshotJsonCodec.currentUtcIso()
            val newRules = mutableListOf<PrefixRule>()
            var skipped = 0
            val invalid = mutableListOf<String>()

            for (token in tokens) {
                val parsed = VnPhoneParser.parsePrefix(token, customDomesticLength = null)
                if (!parsed.isValid) {
                    invalid.add(token)
                    continue
                }
                val key = parsed.normalizedPrefix to parsed.totalDomesticDigits
                if (!existingKeys.add(key)) {
                    skipped++
                    continue
                }
                newRules.add(
                    PrefixRule(
                        rawInput = parsed.normalizedPrefix,
                        note = parsed.regionLabel,
                        isEnabled = true,
                        customDomesticLength = null,
                        createdAt = nowIso,
                    )
                )
            }

            if (newRules.isNotEmpty()) {
                val updated = current.copy(
                    revision = current.revision + 1,
                    updatedAt = nowIso,
                    rules = newRules + current.rules,
                )
                persistSnapshotLocked(updated)
                _snapshotFlow.value = updated
            }

            Triple(newRules.size, skipped, invalid)
        }
    }

    /**
     * Thêm một đầu số gợi ý từ danh sách Việt Nam.
     *
     * @return `true` nếu thêm mới thành công, `false` nếu đầu số đã tồn tại hoặc không hợp lệ.
     */
    fun addPreset(preset: SpamPreset): Boolean {
        val defaultParsed = VnPhoneParser.parsePrefix(preset.prefix, customDomesticLength = null)
        val customLength = if (defaultParsed.isValid && defaultParsed.totalDomesticDigits == preset.domesticLength) {
            null
        } else {
            preset.domesticLength
        }
        return addRule(
            rawInput = preset.prefix,
            note = preset.title,
            customDomesticLength = customLength,
        ) == null
    }

    /** Bật/tắt trạng thái hoạt động của một đầu số theo [ruleId]. */
    fun toggleRule(ruleId: String) {
        synchronized(snapshotLock) {
            val current = _snapshotFlow.value
            val idx = current.rules.indexOfFirst { it.id == ruleId }
            if (idx < 0) return

            val updatedRules = current.rules.toMutableList()
            val target = updatedRules[idx]
            updatedRules[idx] = target.copy(isEnabled = !target.isEnabled)

            val updated = current.copy(
                revision = current.revision + 1,
                updatedAt = SnapshotJsonCodec.currentUtcIso(),
                rules = updatedRules,
            )
            persistSnapshotLocked(updated)
            _snapshotFlow.value = updated
        }
    }

    /** Xóa đầu số khỏi danh sách chặn theo [ruleId]. */
    fun deleteRule(ruleId: String) {
        synchronized(snapshotLock) {
            val current = _snapshotFlow.value
            val updatedRules = current.rules.filterNot { it.id == ruleId }
            if (updatedRules.size == current.rules.size) return

            val updated = current.copy(
                revision = current.revision + 1,
                updatedAt = SnapshotJsonCodec.currentUtcIso(),
                rules = updatedRules,
            )
            persistSnapshotLocked(updated)
            _snapshotFlow.value = updated
        }
    }

    /** Khôi phục danh sách 5 đầu số mặc định ban đầu từ tài nguyên đóng gói sẵn. */
    fun resetToDefaults() {
        synchronized(snapshotLock) {
            val defaults = loadBundledDefaultSnapshot()
            persistSnapshotLocked(defaults)
            _snapshotFlow.value = defaults
        }
    }

    /**
     * Thêm một số điện thoại vào danh sách ngoại lệ (whitelist).
     *
     * @return `null` nếu thành công, hoặc thông báo lỗi tiếng Việt nếu số sai/đã tồn tại.
     */
    fun addWhitelist(rawNumber: String, note: String): String? {
        val normalizedE164 = VnPhoneParser.normalizeSingleNumber(rawNumber)
            ?: return "Số điện thoại Việt Nam chưa hợp lệ (vd: 02489123456 hoặc +842489123456)."

        val trimmedRaw = rawNumber.trim()
        val trimmedNote = note.trim()

        return synchronized(snapshotLock) {
            val current = _snapshotFlow.value
            val isDuplicate = current.whitelist.any { entry ->
                VnPhoneParser.normalizeSingleNumber(entry.rawNumber) == normalizedE164
            }
            if (isDuplicate) {
                "Số này đã có trong danh sách ngoại lệ."
            } else {
                val entry = WhitelistEntry(
                    rawNumber = trimmedRaw,
                    note = trimmedNote,
                )
                val updated = current.copy(
                    revision = current.revision + 1,
                    updatedAt = SnapshotJsonCodec.currentUtcIso(),
                    whitelist = listOf(entry) + current.whitelist,
                )
                persistSnapshotLocked(updated)
                _snapshotFlow.value = updated
                null
            }
        }
    }

    /** Xóa một số khỏi danh sách ngoại lệ theo [entryId]. */
    fun deleteWhitelist(entryId: String) {
        synchronized(snapshotLock) {
            val current = _snapshotFlow.value
            val updatedWhitelist = current.whitelist.filterNot { it.id == entryId }
            if (updatedWhitelist.size == current.whitelist.size) return

            val updated = current.copy(
                revision = current.revision + 1,
                updatedAt = SnapshotJsonCodec.currentUtcIso(),
                whitelist = updatedWhitelist,
            )
            persistSnapshotLocked(updated)
            _snapshotFlow.value = updated
        }
    }

    /**
     * Ghi nhận một cuộc gọi rác vừa bị chặn (mới nhất ở đầu danh sách, tối đa 200 bản ghi).
     */
    fun recordBlockedCall(record: BlockedCallRecord) {
        synchronized(historyLock) {
            val updated = (listOf(record) + _blockedHistoryFlow.value).take(MAX_BLOCKED_HISTORY_ENTRIES)
            writeFileAtomically(HISTORY_FILE_NAME, SnapshotJsonCodec.encodeBlockedHistory(updated))
            _blockedHistoryFlow.value = updated
        }
    }

    /** Xóa toàn bộ nhật ký cuộc gọi đã chặn. */
    fun clearBlockedHistory() {
        synchronized(historyLock) {
            writeFileAtomically(HISTORY_FILE_NAME, "[]")
            _blockedHistoryFlow.value = emptyList()
        }
    }

    /** Cập nhật và lưu tùy chọn hành vi khi chặn cuộc gọi. */
    fun updateSettings(settings: ShieldSettings) {
        synchronized(settingsLock) {
            writeFileAtomically(SETTINGS_FILE_NAME, SnapshotJsonCodec.encodeSettings(settings))
            _settingsFlow.value = settings
        }
    }

    /** Xuất toàn bộ cấu hình hiện tại ra chuỗi JSON tương thích iOS. */
    fun exportJsonString(): String = SnapshotJsonCodec.encodeSnapshot(currentSnapshot())

    /**
     * Nhập cấu hình từ chuỗi JSON, kiểm tra tính hợp lệ của từng đầu số và cập nhật revision/updatedAt.
     *
     * @return `null` nếu nhập thành công, hoặc thông báo lỗi tiếng Việt nếu dữ liệu không hợp lệ.
     */
    fun importJsonString(jsonText: String): String? {
        val trimmed = jsonText.trim()
        if (trimmed.isEmpty()) {
            return "JSON cấu hình không hợp lệ hoặc sai định dạng ngày ISO-8601 (YYYY-MM-DDTHH:MM:SSZ)."
        }

        val imported = try {
            SnapshotJsonCodec.decodeSnapshot(trimmed)
        } catch (e: IllegalArgumentException) {
            return e.message
                ?: "JSON cấu hình không hợp lệ hoặc sai định dạng ngày ISO-8601 (YYYY-MM-DDTHH:MM:SSZ)."
        }

        imported.rules.forEachIndexed { index, rule ->
            val parsed = VnPhoneParser.parseRule(rule)
            if (!parsed.isValid) {
                val reason = parsed.errorMessage ?: "Đầu số không hợp lệ."
                return "Đầu số không hợp lệ tại vị trí ${index + 1} (${rule.rawInput}): $reason"
            }
        }

        synchronized(snapshotLock) {
            val current = _snapshotFlow.value
            val updated = imported.copy(
                maxEntriesPerShard = imported.maxEntriesPerShard.coerceIn(
                    MIN_ENTRIES_PER_SHARD,
                    MAX_ENTRIES_PER_SHARD,
                ),
                revision = maxOf(imported.revision, current.revision) + 1,
                updatedAt = SnapshotJsonCodec.currentUtcIso(),
            )
            persistSnapshotLocked(updated)
            _snapshotFlow.value = updated
        }
        return null
    }

    // --- Private helpers ---

    private fun existingRuleKey(rule: PrefixRule): Pair<String, Int>? {
        val parsed = VnPhoneParser.parseRule(rule)
        if (parsed.isValid) {
            return parsed.normalizedPrefix to parsed.totalDomesticDigits
        }
        val trimmed = rule.rawInput.trim()
        val length = rule.customDomesticLength ?: return null
        return if (trimmed.isNotEmpty()) trimmed to length else null
    }

    private fun loadOrInitSnapshot(): BlockingSnapshot {
        val snapshotFile = File(filesDir, SNAPSHOT_FILE_NAME)
        if (snapshotFile.isFile) {
            try {
                val content = snapshotFile.readText(Charsets.UTF_8)
                return SnapshotJsonCodec.decodeSnapshot(content)
            } catch (_: Exception) {
                // Nếu file trên đĩa bị hỏng, tự động khôi phục từ bộ mặc định đóng gói sẵn.
            }
        }

        val defaults = loadBundledDefaultSnapshot()
        runCatching { persistSnapshotLocked(defaults) }
        return defaults
    }

    private fun loadBundledDefaultSnapshot(): BlockingSnapshot {
        return try {
            val json = appContext.assets.open(DEFAULT_RULES_ASSET)
                .bufferedReader(Charsets.UTF_8)
                .use { it.readText() }
            SnapshotJsonCodec.decodeSnapshot(json)
        } catch (_: Exception) {
            BlockingSnapshot(
                schemaVersion = 1,
                revision = 1,
                updatedAt = SnapshotJsonCodec.currentUtcIso(),
                maxEntriesPerShard = DEFAULT_MAX_ENTRIES_PER_SHARD,
                rules = emptyList(),
                whitelist = emptyList(),
            )
        }
    }

    private fun loadBundledPresets(): List<SpamPreset> {
        return try {
            val json = appContext.assets.open(PRESETS_ASSET)
                .bufferedReader(Charsets.UTF_8)
                .use { it.readText() }
            SnapshotJsonCodec.decodePresets(json)
        } catch (_: Exception) {
            emptyList()
        }
    }

    private fun loadBlockedHistory(): List<BlockedCallRecord> {
        val historyFile = File(filesDir, HISTORY_FILE_NAME)
        if (!historyFile.isFile) {
            return emptyList()
        }
        return try {
            SnapshotJsonCodec.decodeBlockedHistory(historyFile.readText(Charsets.UTF_8))
                .take(MAX_BLOCKED_HISTORY_ENTRIES)
        } catch (_: Exception) {
            emptyList()
        }
    }

    private fun loadSettings(): ShieldSettings {
        val settingsFile = File(filesDir, SETTINGS_FILE_NAME)
        if (!settingsFile.isFile) {
            return ShieldSettings()
        }
        return try {
            SnapshotJsonCodec.decodeSettings(settingsFile.readText(Charsets.UTF_8))
        } catch (_: Exception) {
            ShieldSettings()
        }
    }

    private fun persistSnapshotLocked(snapshot: BlockingSnapshot) {
        writeFileAtomically(SNAPSHOT_FILE_NAME, SnapshotJsonCodec.encodeSnapshot(snapshot))
    }

    private fun writeFileAtomically(fileName: String, content: String) {
        if (!filesDir.exists()) {
            filesDir.mkdirs()
        }
        val targetFile = File(filesDir, fileName)
        val tempFile = File(filesDir, "$fileName.tmp")
        val bytes = content.toByteArray(Charsets.UTF_8)

        FileOutputStream(tempFile).use { fos ->
            fos.write(bytes)
            fos.flush()
            runCatching { fos.fd.sync() }
        }

        try {
            Files.move(
                tempFile.toPath(),
                targetFile.toPath(),
                StandardCopyOption.REPLACE_EXISTING,
                StandardCopyOption.ATOMIC_MOVE,
            )
        } catch (_: AtomicMoveNotSupportedException) {
            Files.move(
                tempFile.toPath(),
                targetFile.toPath(),
                StandardCopyOption.REPLACE_EXISTING,
            )
        } catch (_: Exception) {
            if (!tempFile.renameTo(targetFile)) {
                if (targetFile.exists()) {
                    targetFile.delete()
                }
                if (!tempFile.renameTo(targetFile)) {
                    targetFile.writeBytes(bytes)
                    tempFile.delete()
                }
            }
        }
    }

    companion object {
        private const val SNAPSHOT_FILE_NAME = "blocking_snapshot.json"
        private const val HISTORY_FILE_NAME = "blocked_history.json"
        private const val SETTINGS_FILE_NAME = "shield_settings.json"
        private const val DEFAULT_RULES_ASSET = "default_rules.json"
        private const val PRESETS_ASSET = "vn_spam_presets.json"
        private const val DEFAULT_MAX_ENTRIES_PER_SHARD = 460_000
        private const val MIN_ENTRIES_PER_SHARD = 100_000
        private const val MAX_ENTRIES_PER_SHARD = 2_000_000
        const val MAX_BLOCKED_HISTORY_ENTRIES = 200

        @Volatile
        private var instance: ShieldRepository? = null

        /**
         * Trả về thể hiện singleton duy nhất của [ShieldRepository] gắn với `applicationContext`.
         */
        fun getInstance(context: Context): ShieldRepository {
            val appContext = context.applicationContext ?: context
            val current = instance
            if (current != null && current.appContext === appContext) {
                return current
            }
            return synchronized(this) {
                val rechecked = instance
                if (rechecked != null && rechecked.appContext === appContext) {
                    rechecked
                } else {
                    ShieldRepository(appContext).also { instance = it }
                }
            }
        }
    }
}
