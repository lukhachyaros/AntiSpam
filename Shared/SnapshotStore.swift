import Foundation

enum SnapshotStore {
    static let localSyncPort: UInt16 = 48921
    static let defaultTotalShards: Int = 6
    static let defaultMaxEntriesPerShard: Int = 2_000_000

    private static let defaultRulesResourceName = "default_rules"
    private static let defaultRulesResourceExtension = "json"
    private static let mainSnapshotFilename = "rules_snapshot.json"
    private static let extensionCachedFilename = "cached_snapshot.json"

    static func makeEncoder() -> JSONEncoder {
        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        return encoder
    }

    static func makeDecoder() -> JSONDecoder {
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        return decoder
    }

    static func encode(_ snapshot: BlockingSnapshot) -> Data? {
        try? makeEncoder().encode(snapshot)
    }

    static func decode(_ data: Data) -> BlockingSnapshot? {
        try? makeDecoder().decode(BlockingSnapshot.self, from: data)
    }

    static func loadBundledDefault(bundle: Bundle = .main) -> BlockingSnapshot {
        guard let url = bundle.url(
            forResource: defaultRulesResourceName,
            withExtension: defaultRulesResourceExtension
        ),
              let snapshot = readSnapshot(from: url)
        else {
            return .empty()
        }
        return snapshot
    }

    static func loadAppGroupSnapshot(bundle: Bundle = .main) -> BlockingSnapshot? {
        guard let url = appGroupSnapshotURL(bundle: bundle) else {
            return nil
        }
        return readSnapshot(from: url)
    }

    @discardableResult
    static func saveAppGroupSnapshot(_ snapshot: BlockingSnapshot, bundle: Bundle = .main) -> Bool {
        guard let url = appGroupSnapshotURL(bundle: bundle) else {
            return false
        }
        return writeSnapshot(snapshot, to: url)
    }

    static func loadMainAppSnapshot() -> BlockingSnapshot? {
        guard let url = mainAppSnapshotURL() else {
            return nil
        }
        return readSnapshot(from: url)
    }

    @discardableResult
    static func saveMainAppSnapshot(_ snapshot: BlockingSnapshot) -> Bool {
        guard let url = mainAppSnapshotURL() else {
            return false
        }
        return writeSnapshot(snapshot, to: url)
    }

    static func loadExtensionCachedSnapshot() -> BlockingSnapshot? {
        guard let url = extensionCachedSnapshotURL() else {
            return nil
        }
        return readSnapshot(from: url)
    }

    @discardableResult
    static func saveExtensionCachedSnapshot(_ snapshot: BlockingSnapshot) -> Bool {
        guard let url = extensionCachedSnapshotURL() else {
            return false
        }
        return writeSnapshot(snapshot, to: url)
    }

    static func pickNewest(_ a: BlockingSnapshot?, _ b: BlockingSnapshot?) -> BlockingSnapshot? {
        switch (a, b) {
        case (nil, nil):
            return nil
        case let (lhs?, nil):
            return lhs
        case let (nil, rhs?):
            return rhs
        case let (lhs?, rhs?):
            if lhs.updatedAt != rhs.updatedAt {
                return lhs.updatedAt > rhs.updatedAt ? lhs : rhs
            }
            return lhs.revision >= rhs.revision ? lhs : rhs
        }
    }

    // MARK: - Private File Helpers

    private static func appGroupSnapshotURL(bundle: Bundle) -> URL? {
        guard let rawGroupID = bundle.object(forInfoDictionaryKey: "VNAppGroupID") as? String else {
            return nil
        }
        let groupID = rawGroupID.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !groupID.isEmpty else {
            return nil
        }
        // Only query App Group container when VNAppGroupID is explicitly configured,
        // avoiding sandbox issues on Free Apple ID builds without App Group entitlements.
        guard let containerURL = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: groupID) else {
            return nil
        }
        return containerURL.appendingPathComponent(mainSnapshotFilename, isDirectory: false)
    }

    private static func mainAppSnapshotURL() -> URL? {
        FileManager.default
            .urls(for: .documentDirectory, in: .userDomainMask)
            .first?
            .appendingPathComponent(mainSnapshotFilename, isDirectory: false)
    }

    private static func extensionCachedSnapshotURL() -> URL? {
        FileManager.default
            .urls(for: .applicationSupportDirectory, in: .userDomainMask)
            .first?
            .appendingPathComponent(extensionCachedFilename, isDirectory: false)
    }

    private static func readSnapshot(from url: URL) -> BlockingSnapshot? {
        guard let data = try? Data(contentsOf: url) else {
            return nil
        }
        return decode(data)
    }

    private static func writeSnapshot(_ snapshot: BlockingSnapshot, to url: URL) -> Bool {
        guard let data = encode(snapshot) else {
            return false
        }
        let directory = url.deletingLastPathComponent()
        do {
            try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
            try data.write(to: url, options: .atomic)
            return true
        } catch {
            return false
        }
    }
}
