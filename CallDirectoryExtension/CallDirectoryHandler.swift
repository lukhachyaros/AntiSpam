import Foundation
import CallKit

/// CallKit Call Directory Extension principal handler shared across all 6 shard extensions.
/// Exposed under the fixed Objective-C class name `VNCallDirectoryHandler` so every
/// `Extensions/Ext*/Info.plist` resolves it regardless of module/bundle ID rewriting.
@objc(VNCallDirectoryHandler)
final class CallDirectoryHandler: CXCallDirectoryProvider, CXCallDirectoryExtensionContextDelegate {
    private static let insertionBatchSize: Int64 = 10_000

    private let streamQueue = DispatchQueue(
        label: "com.vnspamshield.callkit.stream",
        qos: .userInitiated
    )

    override func beginRequest(with context: CXCallDirectoryExtensionContext) {
        context.delegate = self

        let shardIndex = (Bundle.main.object(forInfoDictionaryKey: "VNShardIndex") as? Int) ?? 0
        let rawTotalShards = (Bundle.main.object(forInfoDictionaryKey: "VNTotalShards") as? Int)
            ?? SnapshotStore.defaultTotalShards
        let totalShards = max(1, rawTotalShards)

        resolveSnapshot(shardIndex: shardIndex) { snapshot in
            self.streamSnapshot(
                snapshot,
                shardIndex: shardIndex,
                totalShards: totalShards,
                context: context
            )
        }
    }

    func requestFailed(for extensionContext: CXCallDirectoryExtensionContext, withError error: Error) {
        NSLog("[VNSpamShieldExt] CallDirectory request failed: %@", error.localizedDescription)
    }

    // MARK: - 4-Tier Snapshot Waterfall

    private func resolveSnapshot(
        shardIndex: Int,
        completion: @escaping (BlockingSnapshot) -> Void
    ) {
        let bundledDefault = SnapshotStore.loadBundledDefault(bundle: .main)

        // Tier 1: Shared App Group container (available on Paid Apple Developer builds).
        if let appGroupSnapshot = SnapshotStore.loadAppGroupSnapshot(bundle: .main) {
            let resolved = SnapshotStore.pickNewest(appGroupSnapshot, bundledDefault) ?? appGroupSnapshot
            completion(resolved)
            return
        }

        // Tier 2: Fast ephemeral local loopback bridge when the foreground app triggers reload.
        guard let bridgeURL = URL(
            string: "http://127.0.0.1:\(SnapshotStore.localSyncPort)/snapshot.json?shard=\(shardIndex)"
        ) else {
            completion(resolveCachedOrBundled(bundledDefault: bundledDefault))
            return
        }

        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 1.5
        config.timeoutIntervalForResource = 2.5
        config.waitsForConnectivity = false
        config.requestCachePolicy = .reloadIgnoringLocalCacheData

        let session = URLSession(configuration: config)
        let task = session.dataTask(with: bridgeURL) { data, response, error in
            // Always invalidate the ephemeral session here to avoid retaining session internals.
            defer { session.finishTasksAndInvalidate() }

            if error == nil,
               let httpResponse = response as? HTTPURLResponse,
               httpResponse.statusCode == 200,
               let data = data,
               let fetched = SnapshotStore.decode(data) {
                SnapshotStore.saveExtensionCachedSnapshot(fetched)
                let resolved = SnapshotStore.pickNewest(fetched, bundledDefault) ?? fetched
                completion(resolved)
                return
            }

            // Tier 3 & 4: Fallback to newest of extension cache vs bundled default_rules.json.
            completion(self.resolveCachedOrBundled(bundledDefault: bundledDefault))
        }
        task.resume()
    }

    private func resolveCachedOrBundled(bundledDefault: BlockingSnapshot) -> BlockingSnapshot {
        let cached = SnapshotStore.loadExtensionCachedSnapshot()
        return SnapshotStore.pickNewest(cached, bundledDefault) ?? bundledDefault
    }

    // MARK: - Streaming Insertion

    private func streamSnapshot(
        _ snapshot: BlockingSnapshot,
        shardIndex: Int,
        totalShards: Int,
        context: CXCallDirectoryExtensionContext
    ) {
        streamQueue.async {
            let summary = RangePartitioner.buildPlan(snapshot: snapshot, totalShards: totalShards)
            let ranges: [PhoneRange]
            if shardIndex >= 0 && shardIndex < summary.shards.count {
                ranges = summary.shards[shardIndex].ranges
            } else {
                ranges = []
            }

            if context.isIncremental {
                context.removeAllBlockingEntries()
            }

            // CallKit strictly requires positive, ascending phone numbers and imposes a tight
            // extension memory limit (~15 MB), so flush autoreleased temporaries every 10k entries.
            var lastInserted: Int64 = 0
            let batchSize = Self.insertionBatchSize

            for range in ranges {
                guard range.start <= range.end else { continue }
                if lastInserted == Int64.max { break }

                var batchStart = max(range.start, lastInserted + 1)
                while batchStart <= range.end {
                    let remaining = range.end - batchStart
                    let batchEnd = batchStart + min(batchSize - 1, remaining)

                    autoreleasepool {
                        var number = batchStart
                        while number <= batchEnd {
                            if number > lastInserted {
                                context.addBlockingEntry(withNextSequentialPhoneNumber: number)
                                lastInserted = number
                            }
                            if number == Int64.max { break }
                            number += 1
                        }
                    }

                    if batchEnd == Int64.max { break }
                    batchStart = batchEnd + 1
                }
            }

            context.completeRequest()
        }
    }
}
