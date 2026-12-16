import CallKit
import Foundation
import SwiftUI

/// Describes which transport delivered the latest configuration snapshot to CallKit extensions.
enum SyncChannelUsed: Equatable {
    case none
    case appGroup
    case localBridge(ackedCount: Int, enabledCount: Int)
    case bundledFallbackOnly
}

/// Live CallKit extension state and reload diagnostics for a single shard channel.
struct ShardSyncStatus: Identifiable, Equatable {
    var id: Int { shardIndex }
    let shardIndex: Int
    let displayName: String
    let bundleIdentifier: String
    var enabledState: ExtensionEnabledState
    var lastReloadError: String?
    var isReloading: Bool
}

/// Main application state and CallKit synchronization coordinator for VNSpamShield.
@MainActor
final class SpamShieldViewModel: ObservableObject {
    @Published var snapshot: BlockingSnapshot
    @Published var shardStatuses: [ShardSyncStatus]
    @Published var isSyncing: Bool = false
    @Published var syncProgressText: String = ""
    @Published var lastSyncChannel: SyncChannelUsed = .none
    @Published var lastSyncDate: Date? = nil
    @Published var diagnosticLogs: [String] = []
    @Published var hasUnsyncedChanges: Bool = false

    private static let maxLogEntries = 200
    private static let logTimeFormatter: DateFormatter = {
        let formatter = DateFormatter()
        formatter.locale = Locale(identifier: "vi_VN")
        formatter.dateFormat = "HH:mm:ss"
        return formatter
    }()

    var totalShards: Int {
        if !shardStatuses.isEmpty {
            return shardStatuses.count
        }
        return max(
            1,
            Bundle.main.object(forInfoDictionaryKey: "VNTotalShards") as? Int
                ?? SnapshotStore.defaultTotalShards
        )
    }

    var partitionSummary: PartitionSummary {
        RangePartitioner.buildPlan(snapshot: snapshot, totalShards: totalShards)
    }

    var enabledChannelsCount: Int {
        shardStatuses.filter { $0.enabledState == .enabled }.count
    }

    init() {
        let bundled = SnapshotStore.loadBundledDefault()
        let saved = SnapshotStore.loadMainAppSnapshot()

        let resolvedSnapshot: BlockingSnapshot
        if let saved {
            var newest = SnapshotStore.pickNewest(saved, bundled) ?? saved
            if newest.maxEntriesPerShard > 1_000_000 && bundled.maxEntriesPerShard <= 1_000_000 {
                newest.maxEntriesPerShard = bundled.maxEntriesPerShard
            }
            resolvedSnapshot = newest
            if newest != saved {
                SnapshotStore.saveMainAppSnapshot(newest)
            }
        } else {
            resolvedSnapshot = bundled
            SnapshotStore.saveMainAppSnapshot(bundled)
        }

        self.snapshot = resolvedSnapshot
        self.shardStatuses = Self.buildInitialShardStatuses()

        if saved == nil {
            appendLog("Khởi tạo cấu hình mặc định (\(resolvedSnapshot.rules.count) đầu số).")
        } else if resolvedSnapshot != saved {
            appendLog("Đã áp dụng cấu hình mới hơn từ gói .ipa (rev #\(resolvedSnapshot.revision)).")
        }

        refreshExtensionStatuses()
    }

    // MARK: - Rule & Whitelist Mutations

    func addRule(rawInput: String, note: String, customDomesticLength: Int? = nil) -> String? {
        let parsed = VNPhoneParser.parsePrefix(rawInput, customDomesticLength: customDomesticLength)
        guard parsed.isValid else {
            return parsed.errorMessage ?? "Đầu số không hợp lệ."
        }

        let isDuplicate = snapshot.rules.contains { existing in
            let existingParsed = VNPhoneParser.parseRule(existing)
            if existingParsed.isValid {
                return existingParsed.normalizedPrefix == parsed.normalizedPrefix
            }
            return existing.rawInput.trimmingCharacters(in: .whitespacesAndNewlines) == parsed.normalizedPrefix
        }
        if isDuplicate {
            return "Đầu số \(parsed.normalizedPrefix) đã tồn tại trong danh sách."
        }

        let trimmedNote = note.trimmingCharacters(in: .whitespacesAndNewlines)
        let newRule = PrefixRule(
            rawInput: parsed.normalizedPrefix,
            note: trimmedNote,
            isEnabled: true,
            customDomesticLength: customDomesticLength,
            createdAt: Date()
        )

        snapshot.rules.insert(newRule, at: 0)
        markSnapshotModified(logMessage: "Đã thêm đầu số \(newRule.rawInput).")
        return nil
    }

    func addBulkRules(text: String) -> (added: Int, skipped: Int, invalid: [String]) {
        let tokens = VNPhoneParser.parseBulkPrefixes(text)
        var existingPrefixes = Set(
            snapshot.rules.map { rule -> String in
                let parsed = VNPhoneParser.parseRule(rule)
                return parsed.isValid
                    ? parsed.normalizedPrefix
                    : rule.rawInput.trimmingCharacters(in: .whitespacesAndNewlines)
            }
        )

        var newRules: [PrefixRule] = []
        var skipped = 0
        var invalid: [String] = []
        let now = Date()

        for token in tokens {
            let parsed = VNPhoneParser.parsePrefix(token, customDomesticLength: nil)
            guard parsed.isValid else {
                invalid.append(token)
                continue
            }
            guard !existingPrefixes.contains(parsed.normalizedPrefix) else {
                skipped += 1
                continue
            }

            existingPrefixes.insert(parsed.normalizedPrefix)
            newRules.append(
                PrefixRule(
                    rawInput: parsed.normalizedPrefix,
                    note: parsed.regionLabel,
                    isEnabled: true,
                    customDomesticLength: nil,
                    createdAt: now
                )
            )
        }

        if !newRules.isEmpty {
            snapshot.rules.insert(contentsOf: newRules, at: 0)
            markSnapshotModified(logMessage: "Nhập hàng loạt: +\(newRules.count) đầu số, bỏ qua \(skipped) trùng.")
        }

        return (added: newRules.count, skipped: skipped, invalid: invalid)
    }

    func toggleRule(_ id: UUID) {
        guard let index = snapshot.rules.firstIndex(where: { $0.id == id }) else {
            return
        }
        snapshot.rules[index].isEnabled.toggle()
        let stateText = snapshot.rules[index].isEnabled ? "Bật" : "Tắt"
        markSnapshotModified(logMessage: "\(stateText) đầu số \(snapshot.rules[index].rawInput).")
    }

    func deleteRules(at offsets: IndexSet) {
        guard !offsets.isEmpty else { return }
        snapshot.rules.remove(atOffsets: offsets)
        markSnapshotModified(logMessage: "Đã xóa \(offsets.count) đầu số khỏi danh sách.")
    }

    func deleteRule(_ id: UUID) {
        guard let index = snapshot.rules.firstIndex(where: { $0.id == id }) else {
            return
        }
        let removed = snapshot.rules.remove(at: index)
        markSnapshotModified(logMessage: "Đã xóa đầu số \(removed.rawInput).")
    }

    func addPreset(_ preset: VNSpamPreset) {
        _ = addRule(rawInput: preset.prefix, note: preset.title)
    }

    func addWhitelist(rawNumber: String, note: String) -> String? {
        guard let normalizedE164 = VNPhoneParser.normalizeSingleNumber(rawNumber) else {
            return "Số điện thoại Việt Nam chưa hợp lệ (vd: 02489123456 hoặc +842489123456)."
        }

        let isDuplicate = snapshot.whitelist.contains { entry in
            VNPhoneParser.normalizeSingleNumber(entry.rawNumber) == normalizedE164
        }
        if isDuplicate {
            return "Số này đã có trong danh sách ngoại lệ."
        }

        let entry = WhitelistEntry(
            rawNumber: rawNumber.trimmingCharacters(in: .whitespacesAndNewlines),
            note: note.trimmingCharacters(in: .whitespacesAndNewlines)
        )
        snapshot.whitelist.insert(entry, at: 0)
        markSnapshotModified(logMessage: "Đã thêm ngoại lệ \(entry.rawNumber).")
        return nil
    }

    func deleteWhitelist(at offsets: IndexSet) {
        guard !offsets.isEmpty else { return }
        snapshot.whitelist.remove(atOffsets: offsets)
        markSnapshotModified(logMessage: "Đã xóa \(offsets.count) số ngoại lệ.")
    }

    func deleteWhitelist(_ id: UUID) {
        guard let index = snapshot.whitelist.firstIndex(where: { $0.id == id }) else {
            return
        }
        let removed = snapshot.whitelist.remove(at: index)
        markSnapshotModified(logMessage: "Đã xóa ngoại lệ \(removed.rawNumber).")
    }

    func updateMaxEntriesPerShard(_ limit: Int) {
        let clamped = min(
            max(limit, RangePartitioner.minimumEntriesPerShard),
            RangePartitioner.maximumEntriesPerShard
        )
        guard snapshot.maxEntriesPerShard != clamped else { return }
        snapshot.maxEntriesPerShard = clamped
        markSnapshotModified(logMessage: "Đã cập nhật giới hạn mỗi kênh: \(clamped) số.")
    }

    // MARK: - Evaluation & JSON Import/Export

    func evaluatePhoneNumber(_ raw: String) -> NumberCheckResult {
        RangePartitioner.evaluateNumber(raw, snapshot: snapshot, totalShards: totalShards)
    }

    func exportJSONString() -> String {
        guard let data = SnapshotStore.encode(snapshot),
              let text = String(data: data, encoding: .utf8)
        else {
            return "{}"
        }
        return text
    }

    func importJSONString(_ json: String) -> String? {
        let trimmed = json.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty,
              let data = trimmed.data(using: .utf8),
              var imported = SnapshotStore.decode(data)
        else {
            return "JSON cấu hình không hợp lệ hoặc sai định dạng ngày ISO-8601 (YYYY-MM-DDTHH:MM:SSZ)."
        }

        guard imported.schemaVersion >= 1 else {
            return "Phiên bản cấu hình không được hỗ trợ (schemaVersion: \(imported.schemaVersion))."
        }

        imported.maxEntriesPerShard = min(
            max(imported.maxEntriesPerShard, RangePartitioner.minimumEntriesPerShard),
            RangePartitioner.maximumEntriesPerShard
        )
        imported.revision = max(imported.revision, snapshot.revision) + 1
        imported.updatedAt = Date()

        snapshot = imported
        hasUnsyncedChanges = true
        SnapshotStore.saveMainAppSnapshot(snapshot)
        appendLog("Đã nhập JSON: \(imported.rules.count) đầu số, \(imported.whitelist.count) ngoại lệ (rev #\(imported.revision)).")
        return nil
    }

    // MARK: - CallKit Discovery, Status & Sync

    func refreshExtensionStatuses() {
        guard !isSyncing else { return }

        let discovered = ExtensionDiscovery.discoverExtensions()
        if !discovered.isEmpty {
            mergeDiscoveredExtensions(discovered)
        }

        let targets = shardStatuses.filter { !$0.bundleIdentifier.isEmpty }
        guard !targets.isEmpty else { return }

        Task { [weak self] in
            guard let self else { return }
            await self.refreshDiscoveredStatusesAsync()
        }
    }

    func syncAllExtensions() {
        guard !isSyncing else { return }

        isSyncing = true
        syncProgressText = "Đang chuẩn bị dữ liệu đồng bộ..."
        snapshot.revision += 1
        snapshot.updatedAt = Date()
        SnapshotStore.saveMainAppSnapshot(snapshot)

        let appGroupSaved = SnapshotStore.saveAppGroupSnapshot(snapshot)
        let currentSnapshot = snapshot

        Task { [weak self] in
            guard let self else { return }
            await self.performSync(snapshotToSync: currentSnapshot, appGroupSaved: appGroupSaved)
        }
    }

    func openSystemCallBlockingSettings() {
        CXCallDirectoryManager.sharedInstance.openSettings { [weak self] error in
            guard let error else { return }
            Task { @MainActor [weak self] in
                self?.appendLog("Không mở được Cài đặt CallKit: \(Self.describeCallKitError(error))")
            }
        }
    }

    // MARK: - Private Sync Helpers

    private func performSync(snapshotToSync: BlockingSnapshot, appGroupSaved: Bool) async {
        defer {
            isSyncing = false
            syncProgressText = ""
        }

        let discovered = ExtensionDiscovery.discoverExtensions()
        if !discovered.isEmpty {
            mergeDiscoveredExtensions(discovered)
        }

        let hasAnyBundleID = shardStatuses.contains { !$0.bundleIdentifier.isEmpty }
        guard hasAnyBundleID else {
            appendLog("Không tìm thấy Call Directory Extension (.appex) trong gói ứng dụng.")
            if appGroupSaved {
                lastSyncChannel = .appGroup
                hasUnsyncedChanges = false
                lastSyncDate = Date()
            }
            return
        }

        await refreshDiscoveredStatusesAsync()

        let reloadIndices = shardStatuses.indices.filter { idx in
            let status = shardStatuses[idx]
            return !status.bundleIdentifier.isEmpty && status.enabledState != .disabled
        }

        for idx in shardStatuses.indices where shardStatuses[idx].enabledState == .disabled {
            appendLog("Kênh \(shardStatuses[idx].shardIndex + 1) đang tắt trong Cài đặt iPhone — bỏ qua.")
        }

        guard !reloadIndices.isEmpty else {
            appendLog("Tất cả \(totalShards) kênh CallKit đang tắt. Vui lòng bật trong Cài đặt → Điện thoại → Chặn cuộc gọi & ID.")
            if appGroupSaved {
                lastSyncChannel = .appGroup
                hasUnsyncedChanges = false
                lastSyncDate = Date()
            } else {
                lastSyncChannel = .none
            }
            return
        }

        guard let payloadData = SnapshotStore.encode(snapshotToSync) else {
            appendLog("Lỗi mã hóa JSON cấu hình trước khi đồng bộ.")
            return
        }

        let server = LocalSyncServer()
        var serverStarted = false
        if !appGroupSaved {
            do {
                try await server.start(payload: payloadData, port: SnapshotStore.localSyncPort)
                serverStarted = true
                // Allow a short margin for the loopback listener to be fully ready for extension requests.
                try? await Task.sleep(nanoseconds: 150_000_000)
            } catch {
                appendLog("Không mở được cầu nối cục bộ 127.0.0.1:\(SnapshotStore.localSyncPort) — \(error.localizedDescription)")
            }
        }
        defer {
            if serverStarted {
                server.stop()
            }
        }

        for idx in reloadIndices {
            let status = shardStatuses[idx]
            shardStatuses[idx].isReloading = true
            shardStatuses[idx].lastReloadError = nil
            syncProgressText = "Đang đồng bộ Kênh \(status.shardIndex + 1)/\(totalShards)..."

            var reloadError: Error? = nil
            let maxLoadingRetries = 3
            for attempt in 0...maxLoadingRetries {
                reloadError = await Self.reloadExtension(withIdentifier: status.bundleIdentifier)
                if let cxError = reloadError as? CXErrorCodeCallDirectoryManagerError,
                   cxError.code == .currentlyLoading,
                   attempt < maxLoadingRetries {
                    syncProgressText = "Kênh \(status.shardIndex + 1)/\(totalShards) đang bận nạp nền, chờ thử lại (\(attempt + 1)/\(maxLoadingRetries))..."
                    try? await Task.sleep(nanoseconds: 2_500_000_000)
                    continue
                }
                break
            }

            if shardStatuses.indices.contains(idx), shardStatuses[idx].bundleIdentifier == status.bundleIdentifier {
                shardStatuses[idx].isReloading = false
                if let reloadError {
                    let message = Self.describeCallKitError(reloadError)
                    shardStatuses[idx].lastReloadError = message
                    if let cxError = reloadError as? CXErrorCodeCallDirectoryManagerError,
                       cxError.code == .extensionDisabled {
                        shardStatuses[idx].enabledState = .disabled
                    }
                    appendLog("Kênh \(status.shardIndex + 1): Lỗi reload — \(message)")
                } else {
                    shardStatuses[idx].enabledState = .enabled
                    appendLog("Kênh \(status.shardIndex + 1): Đã nạp danh sách chặn lên iOS.")
                }
            }

            try? await Task.sleep(nanoseconds: 120_000_000)
        }

        if serverStarted {
            try? await Task.sleep(nanoseconds: 100_000_000)
        }

        let ackedShards = server.ackedShards
        server.stop()
        serverStarted = false

        let enabledCount = enabledChannelsCount
        if appGroupSaved {
            lastSyncChannel = .appGroup
            hasUnsyncedChanges = false
            appendLog("Đồng bộ hoàn tất qua App Group (rev #\(snapshotToSync.revision)).")
        } else if !ackedShards.isEmpty {
            lastSyncChannel = .localBridge(
                ackedCount: ackedShards.count,
                enabledCount: max(enabledCount, ackedShards.count)
            )
            hasUnsyncedChanges = false
            appendLog("Đồng bộ hoàn tất qua cầu nối nội bộ (\(ackedShards.count) kênh đã nhận rev #\(snapshotToSync.revision)).")
        } else {
            lastSyncChannel = .bundledFallbackOnly
            let bundled = SnapshotStore.loadBundledDefault()
            hasUnsyncedChanges = (
                snapshotToSync.rules != bundled.rules
                || snapshotToSync.whitelist != bundled.whitelist
                || snapshotToSync.maxEntriesPerShard != bundled.maxEntriesPerShard
            )
            appendLog("Sandbox Free Apple ID chặn kết nối nội bộ từ Extension; Extension đang dùng dữ liệu nhúng sẵn trong .ipa.")
        }

        lastSyncDate = Date()
    }

    private func refreshDiscoveredStatusesAsync() async {
        let targets = shardStatuses.compactMap { status -> (Int, String)? in
            guard !status.bundleIdentifier.isEmpty else { return nil }
            return (status.shardIndex, status.bundleIdentifier)
        }

        for (shardIndex, bundleIdentifier) in targets {
            let result = await Self.fetchEnabledStatus(forIdentifier: bundleIdentifier)
            guard let idx = shardStatuses.firstIndex(where: {
                $0.bundleIdentifier == bundleIdentifier && $0.shardIndex == shardIndex
            }) else {
                continue
            }
            shardStatuses[idx].enabledState = result
            if result == .enabled,
               shardStatuses[idx].lastReloadError?.contains("đang được hệ thống nạp") == true {
                shardStatuses[idx].lastReloadError = nil
            }
        }
    }

    private func mergeDiscoveredExtensions(_ discovered: [DiscoveredExtension]) {
        let existingByBundleID = Dictionary(
            uniqueKeysWithValues: shardStatuses
                .filter { !$0.bundleIdentifier.isEmpty }
                .map { ($0.bundleIdentifier, $0) }
        )

        shardStatuses = discovered.map { ext in
            let previous = existingByBundleID[ext.bundleIdentifier]
            return ShardSyncStatus(
                shardIndex: ext.shardIndex,
                displayName: ext.displayName,
                bundleIdentifier: ext.bundleIdentifier,
                enabledState: previous?.enabledState ?? .unknown,
                lastReloadError: previous?.lastReloadError,
                isReloading: previous?.isReloading ?? false
            )
        }
    }

    private func markSnapshotModified(logMessage: String) {
        snapshot.revision += 1
        snapshot.updatedAt = Date()
        hasUnsyncedChanges = true
        SnapshotStore.saveMainAppSnapshot(snapshot)
        appendLog(logMessage)
    }

    private func appendLog(_ message: String) {
        let timestamp = Self.logTimeFormatter.string(from: Date())
        diagnosticLogs.insert("[\(timestamp)] \(message)", at: 0)
        if diagnosticLogs.count > Self.maxLogEntries {
            diagnosticLogs.removeLast(diagnosticLogs.count - Self.maxLogEntries)
        }
    }

    private static func buildInitialShardStatuses() -> [ShardSyncStatus] {
        let discovered = ExtensionDiscovery.discoverExtensions()
        if !discovered.isEmpty {
            return discovered.map { ext in
                ShardSyncStatus(
                    shardIndex: ext.shardIndex,
                    displayName: ext.displayName,
                    bundleIdentifier: ext.bundleIdentifier,
                    enabledState: .unknown,
                    lastReloadError: nil,
                    isReloading: false
                )
            }
        }

        let totalCount = max(
            1,
            Bundle.main.object(forInfoDictionaryKey: "VNTotalShards") as? Int
                ?? SnapshotStore.defaultTotalShards
        )
        return (0..<totalCount).map { index in
            ShardSyncStatus(
                shardIndex: index,
                displayName: "Kênh \(index + 1)",
                bundleIdentifier: "",
                enabledState: .unknown,
                lastReloadError: nil,
                isReloading: false
            )
        }
    }

    private final class OnceFlag: @unchecked Sendable {
        private let lock = NSLock()
        private var consumed = false

        func tryAcquire() -> Bool {
            lock.lock()
            defer { lock.unlock() }
            guard !consumed else { return false }
            consumed = true
            return true
        }
    }

    private static func fetchEnabledStatus(forIdentifier identifier: String) async -> ExtensionEnabledState {
        await withCheckedContinuation { continuation in
            let once = OnceFlag()

            CXCallDirectoryManager.sharedInstance.getEnabledStatusForExtension(withIdentifier: identifier) { status, error in
                guard once.tryAcquire() else { return }

                if let error {
                    continuation.resume(returning: .error(describeCallKitError(error)))
                    return
                }

                switch status {
                case .enabled:
                    continuation.resume(returning: .enabled)
                case .disabled:
                    continuation.resume(returning: .disabled)
                case .unknown:
                    continuation.resume(returning: .unknown)
                @unknown default:
                    continuation.resume(returning: .unknown)
                }
            }
        }
    }

    private static func reloadExtension(withIdentifier identifier: String) async -> Error? {
        await withCheckedContinuation { continuation in
            let once = OnceFlag()

            CXCallDirectoryManager.sharedInstance.reloadExtension(withIdentifier: identifier) { error in
                guard once.tryAcquire() else { return }
                continuation.resume(returning: error)
            }
        }
    }

    private nonisolated static func describeCallKitError(_ error: Error) -> String {
        if let cxError = error as? CXErrorCodeCallDirectoryManagerError {
            let codeTag = "[Mã \(cxError.code.rawValue)]"
            switch cxError.code {
            case .extensionDisabled:
                return "Kênh đang bị tắt trong Cài đặt iPhone \(codeTag)."
            case .noExtensionFound:
                return "Không tìm thấy Extension tương ứng \(codeTag)."
            case .loadingInterrupted:
                return "iOS ngắt quá trình nạp (có thể do quá tải bộ nhớ) \(codeTag)."
            case .entriesOutOfOrder:
                return "Thứ tự dãy số không tăng dần \(codeTag)."
            case .duplicateEntries:
                return "Phát hiện số trùng lặp khi nạp \(codeTag)."
            case .maximumEntriesExceeded:
                return "Vượt giới hạn số lượng tối đa của iOS \(codeTag)."
            case .currentlyLoading:
                return "Kênh đang được hệ thống nạp \(codeTag)."
            case .unexpectedIncrementalRemoval:
                return "Lỗi xóa tăng dần CallKit không hợp lệ \(codeTag)."
            case .unknown:
                return "Lỗi CallKit không xác định \(codeTag)."
            @unknown default:
                return "Lỗi CallKit \(codeTag): \(cxError.localizedDescription)"
            }
        }
        return error.localizedDescription
    }
}
