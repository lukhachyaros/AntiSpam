import Foundation

/// Metadata describing an embedded CallKit Call Directory extension discovered at runtime.
struct DiscoveredExtension: Identifiable, Equatable {
    var id: String { bundleIdentifier }
    let bundleIdentifier: String
    let displayName: String
    let shardIndex: Int
}

/// Live CallKit enabled state reported by `CXCallDirectoryManager`.
enum ExtensionEnabledState: Equatable {
    case enabled
    case disabled
    case unknown
    case error(String)
}

/// Discovers embedded Call Directory `.appex` plug-ins dynamically from the host app bundle.
///
/// Sideloading with a Free Apple ID (Sideloadly/SideStore) rewrites extension bundle
/// identifiers, so CallKit reload calls must never hardcode bundle IDs.
enum ExtensionDiscovery {
    private static let callDirectoryPointIdentifier = "com.apple.callkit.call-directory"

    /// Scans `bundle.builtInPlugInsURL` for Call Directory extensions and sorts ascending by `shardIndex`.
    static func discoverExtensions(in bundle: Bundle = .main) -> [DiscoveredExtension] {
        guard let plugInsURL = bundle.builtInPlugInsURL else {
            return []
        }

        let entries: [URL]
        do {
            entries = try FileManager.default.contentsOfDirectory(
                at: plugInsURL,
                includingPropertiesForKeys: nil,
                options: [.skipsHiddenFiles]
            )
        } catch {
            return []
        }

        let appexURLs = entries
            .filter { $0.pathExtension.lowercased() == "appex" }
            .sorted {
                $0.lastPathComponent.localizedStandardCompare($1.lastPathComponent) == .orderedAscending
            }

        var discovered: [DiscoveredExtension] = []
        for url in appexURLs {
            guard let info = readInfoDictionary(at: url),
                  isCallDirectoryExtension(info: info)
            else {
                continue
            }

            let rawBundleID = (info["CFBundleIdentifier"] as? String)?
                .trimmingCharacters(in: .whitespacesAndNewlines)
            let resolvedBundleID = (rawBundleID?.isEmpty == false ? rawBundleID : nil)
                ?? Bundle(url: url)?.bundleIdentifier
            guard let bundleIdentifier = resolvedBundleID, !bundleIdentifier.isEmpty else {
                continue
            }

            let explicitShard = (info["VNShardIndex"] as? NSNumber)?.intValue
                ?? (info["VNShardIndex"] as? Int)
            let shardIndex = explicitShard ?? discovered.count

            let rawDisplayName = (info["CFBundleDisplayName"] as? String)?
                .trimmingCharacters(in: .whitespacesAndNewlines)
            let displayName = (rawDisplayName?.isEmpty == false ? rawDisplayName : nil)
                ?? "Kênh \(shardIndex + 1)"

            discovered.append(
                DiscoveredExtension(
                    bundleIdentifier: bundleIdentifier,
                    displayName: displayName,
                    shardIndex: shardIndex
                )
            )
        }

        return discovered.sorted {
            if $0.shardIndex != $1.shardIndex {
                return $0.shardIndex < $1.shardIndex
            }
            return $0.bundleIdentifier < $1.bundleIdentifier
        }
    }

    private static func readInfoDictionary(at appexURL: URL) -> [String: Any]? {
        if let bundleInfo = Bundle(url: appexURL)?.infoDictionary, !bundleInfo.isEmpty {
            return bundleInfo
        }
        let plistURL = appexURL.appendingPathComponent("Info.plist")
        guard let data = try? Data(contentsOf: plistURL),
              let plist = try? PropertyListSerialization.propertyList(from: data, options: [], format: nil) as? [String: Any]
        else {
            return nil
        }
        return plist
    }

    private static func isCallDirectoryExtension(info: [String: Any]) -> Bool {
        if let nsExtension = info["NSExtension"] as? [String: Any],
           let pointIdentifier = nsExtension["NSExtensionPointIdentifier"] as? String,
           pointIdentifier == callDirectoryPointIdentifier {
            return true
        }
        return info["VNShardIndex"] != nil
    }
}
