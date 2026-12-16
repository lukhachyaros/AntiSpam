import Foundation
import CallKit
import Darwin

/// CallKit Call Directory Extension principal handler shared across shard extensions.
/// Exposed under the fixed Objective-C class name `VNCallDirectoryHandler` so every
/// `Extensions/Ext*/Info.plist` resolves it regardless of module/bundle ID rewriting.
@objc(VNCallDirectoryHandler)
final class CallDirectoryHandler: CXCallDirectoryProvider, CXCallDirectoryExtensionContextDelegate {
    private static let insertionBatchSize: Int64 = 4_096
    private static let yieldIntervalEntries: Int64 = 32_768
    private static let yieldMicroseconds: useconds_t = 1_500
    private static let maxBridgePayloadBytes = 512 * 1024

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

        streamQueue.async {
            // Resolve snapshot and compute only the compact [PhoneRange] inside an inner pool
            // so JSON buffers and temporary structures are freed before CallKit streaming begins.
            let ranges: [PhoneRange] = autoreleasepool {
                let snapshot = Self.resolveSnapshotSync(shardIndex: shardIndex)
                let summary = RangePartitioner.buildPlan(snapshot: snapshot, totalShards: totalShards)
                if shardIndex >= 0 && shardIndex < summary.shards.count {
                    return summary.shards[shardIndex].ranges
                }
                return []
            }

            if context.isIncremental {
                context.removeAllBlockingEntries()
            }

            // CallKit strictly requires positive, ascending phone numbers and imposes a tight
            // extension memory limit, so flush autoreleased temporaries every 4,096 entries and
            // yield briefly every 32,768 entries so XPC buffers drain to callservicesd.
            var lastInserted: Int64 = 0
            var insertedInSession: Int64 = 0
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
                                insertedInSession += 1
                                if insertedInSession % Self.yieldIntervalEntries == 0 {
                                    Darwin.usleep(Self.yieldMicroseconds)
                                }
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

    func requestFailed(for extensionContext: CXCallDirectoryExtensionContext, withError error: Error) {
        NSLog("[VNSpamShieldExt] CallDirectory request failed: %@", error.localizedDescription)
    }

    // MARK: - 4-Tier Snapshot Waterfall (Zero CFNetwork Overhead)

    private static func resolveSnapshotSync(shardIndex: Int) -> BlockingSnapshot {
        let bundledDefault = SnapshotStore.loadBundledDefault(bundle: .main)

        // Tier 1: Shared App Group container (available on Paid Apple Developer builds).
        if let appGroupSnapshot = SnapshotStore.loadAppGroupSnapshot(bundle: .main) {
            return SnapshotStore.pickNewest(appGroupSnapshot, bundledDefault) ?? appGroupSnapshot
        }

        // Tier 2: Pure POSIX loopback fetch when the foreground host app is actively syncing.
        if let fetched = fetchLocalBridgeSnapshot(
            port: SnapshotStore.localSyncPort,
            shardIndex: shardIndex
        ) {
            SnapshotStore.saveExtensionCachedSnapshot(fetched)
            return SnapshotStore.pickNewest(fetched, bundledDefault) ?? fetched
        }

        // Tier 3 & 4: Fallback to newest of extension cache vs bundled default_rules.json.
        let cached = SnapshotStore.loadExtensionCachedSnapshot()
        return SnapshotStore.pickNewest(cached, bundledDefault) ?? bundledDefault
    }

    private static func fetchLocalBridgeSnapshot(port: UInt16, shardIndex: Int) -> BlockingSnapshot? {
        guard port > 0 else { return nil }

        let fd = Darwin.socket(AF_INET, SOCK_STREAM, IPPROTO_TCP)
        guard fd >= 0 else { return nil }
        defer { Darwin.close(fd) }

        var noSigPipe: Int32 = 1
        _ = Darwin.setsockopt(
            fd,
            SOL_SOCKET,
            SO_NOSIGPIPE,
            &noSigPipe,
            socklen_t(MemoryLayout<Int32>.size)
        )

        let origFlags = Darwin.fcntl(fd, F_GETFL, 0)
        guard origFlags >= 0 else { return nil }
        guard Darwin.fcntl(fd, F_SETFL, origFlags | O_NONBLOCK) == 0 else { return nil }

        var addr = sockaddr_in()
        addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = port.bigEndian
        addr.sin_addr = in_addr(s_addr: UInt32(0x7f00_0001).bigEndian)

        let connectRes = withUnsafePointer(to: &addr) { ptr in
            ptr.withMemoryRebound(to: sockaddr.self, capacity: 1) { saPtr in
                Darwin.connect(fd, saPtr, socklen_t(MemoryLayout<sockaddr_in>.size))
            }
        }

        if connectRes != 0 {
            guard errno == EINPROGRESS else {
                return nil
            }
            var pfd = pollfd(fd: fd, events: Int16(POLLOUT), revents: 0)
            let pollRes = Darwin.poll(&pfd, 1, 150)
            guard pollRes > 0 else {
                return nil
            }
            var soError: Int32 = 0
            var soErrorLen = socklen_t(MemoryLayout<Int32>.size)
            guard Darwin.getsockopt(fd, SOL_SOCKET, SO_ERROR, &soError, &soErrorLen) == 0,
                  soError == 0
            else {
                return nil
            }
        }

        // Restore blocking mode with 800ms read/write timeouts.
        _ = Darwin.fcntl(fd, F_SETFL, origFlags)
        var tv = timeval(tv_sec: 0, tv_usec: 800_000)
        _ = Darwin.setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))
        _ = Darwin.setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))

        let request = "GET /snapshot.json?shard=\(shardIndex) HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n"
        let reqBytes = Array(request.utf8)
        var totalSent = 0
        while totalSent < reqBytes.count {
            let sent = reqBytes.withUnsafeBytes { rawBuf -> Int in
                guard let base = rawBuf.baseAddress else { return -1 }
                return Darwin.send(fd, base.advanced(by: totalSent), reqBytes.count - totalSent, 0)
            }
            if sent <= 0 {
                return nil
            }
            totalSent += sent
        }

        var rawResponse = Data()
        var buffer = [UInt8](repeating: 0, count: 8_192)
        while rawResponse.count < maxBridgePayloadBytes {
            let received = buffer.withUnsafeMutableBytes { rawBuf -> Int in
                guard let base = rawBuf.baseAddress else { return -1 }
                return Darwin.recv(fd, base, rawBuf.count, 0)
            }
            if received > 0 {
                rawResponse.append(buffer, count: received)
            } else if received == 0 {
                break
            } else {
                if errno == EINTR { continue }
                return nil
            }
        }

        guard let separatorRange = rawResponse.range(of: Data("\r\n\r\n".utf8)) else {
            return nil
        }

        let headerText = String(decoding: rawResponse[..<separatorRange.lowerBound], as: UTF8.self)
        guard let statusLine = headerText.split(whereSeparator: \.isNewline).first,
              statusLine.contains(" 200 ") || statusLine.hasSuffix(" 200")
        else {
            return nil
        }

        let bodyData = Data(rawResponse[separatorRange.upperBound...])
        return SnapshotStore.decode(bodyData)
    }
}
