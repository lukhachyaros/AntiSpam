import Foundation

struct PrefixRule: Codable, Identifiable, Equatable, Hashable {
    var id: UUID
    var rawInput: String
    var note: String
    var isEnabled: Bool
    var customDomesticLength: Int?
    var createdAt: Date

    init(
        id: UUID = UUID(),
        rawInput: String,
        note: String = "",
        isEnabled: Bool = true,
        customDomesticLength: Int? = nil,
        createdAt: Date = Date()
    ) {
        self.id = id
        self.rawInput = rawInput
        self.note = note
        self.isEnabled = isEnabled
        self.customDomesticLength = customDomesticLength
        self.createdAt = createdAt
    }
}

struct WhitelistEntry: Codable, Identifiable, Equatable, Hashable {
    var id: UUID
    var rawNumber: String
    var note: String

    init(id: UUID = UUID(), rawNumber: String, note: String = "") {
        self.id = id
        self.rawNumber = rawNumber
        self.note = note
    }
}

struct BlockingSnapshot: Codable, Equatable {
    var schemaVersion: Int
    var revision: Int
    var updatedAt: Date
    var maxEntriesPerShard: Int
    var rules: [PrefixRule]
    var whitelist: [WhitelistEntry]

    init(
        schemaVersion: Int = 1,
        revision: Int = 1,
        updatedAt: Date = Date(),
        maxEntriesPerShard: Int = SnapshotStore.defaultMaxEntriesPerShard,
        rules: [PrefixRule] = [],
        whitelist: [WhitelistEntry] = []
    ) {
        self.schemaVersion = schemaVersion
        self.revision = revision
        self.updatedAt = updatedAt
        self.maxEntriesPerShard = maxEntriesPerShard
        self.rules = rules
        self.whitelist = whitelist
    }

    static func empty() -> BlockingSnapshot {
        BlockingSnapshot(
            schemaVersion: 1,
            revision: 0,
            updatedAt: Date(timeIntervalSince1970: 0),
            maxEntriesPerShard: SnapshotStore.defaultMaxEntriesPerShard,
            rules: [],
            whitelist: []
        )
    }
}

struct PhoneRange: Codable, Equatable, Hashable {
    let start: Int64
    let end: Int64

    var count: Int64 {
        end >= start ? (end - start + 1) : 0
    }
}

struct ShardPlan: Equatable, Identifiable {
    var id: Int { shardIndex }
    let shardIndex: Int
    let ranges: [PhoneRange]
    let entryCount: Int64
}

struct PartitionSummary: Equatable {
    let shards: [ShardPlan]
    let totalRequestedEntries: Int64
    let totalAssignedEntries: Int64
    let overflowEntries: Int64
    let appliedWhitelistCount: Int
    let totalCapacity: Int64
}

struct ParsedPrefixResult: Equatable {
    let isValid: Bool
    let normalizedPrefix: String
    let domesticPattern: String
    let e164Preview: String
    let regionLabel: String
    let totalDomesticDigits: Int
    let range: PhoneRange?
    let errorMessage: String?
}

enum NumberCheckResult: Equatable {
    case invalid(String)
    case whitelisted(entry: WhitelistEntry, normalizedE164: Int64)
    case blocked(matchingRules: [PrefixRule], shardIndex: Int, normalizedE164: Int64)
    case overflowNotBlocked(matchingRules: [PrefixRule], normalizedE164: Int64)
    case allowed(normalizedE164: Int64)
}

struct VNSpamPreset: Identifiable, Equatable {
    let id: String
    let prefix: String
    let title: String
    let description: String

    static let catalog: [VNSpamPreset] = [
        VNSpamPreset(
            id: "vn-024730",
            prefix: "024730",
            title: "VoIP Hà Nội (024730)",
            description: "Đầu số tổng đài VoIP tại Hà Nội thường dùng gọi quảng cáo, telesale, nhắc nợ tự động (100.000 số)."
        ),
        VNSpamPreset(
            id: "vn-024710",
            prefix: "024710",
            title: "VoIP Hà Nội (024710)",
            description: "Dải số SIP/VoIP khu vực Hà Nội hay dùng cho tổng đài bán hàng và tiếp thị qua điện thoại (100.000 số)."
        ),
        VNSpamPreset(
            id: "vn-024888",
            prefix: "024888",
            title: "Tổng đài ảo Hà Nội (024888)",
            description: "Đầu số cố định/VoIP Hà Nội thường gặp từ các chiến dịch telesale chứng khoán, bảo hiểm (100.000 số)."
        ),
        VNSpamPreset(
            id: "vn-024777",
            prefix: "024777",
            title: "VoIP Hà Nội (024777)",
            description: "Đầu số tổng đài doanh nghiệp khu vực Hà Nội hay phát sinh cuộc gọi làm phiền (100.000 số)."
        ),
        VNSpamPreset(
            id: "vn-028730",
            prefix: "028730",
            title: "VoIP TP.HCM (028730)",
            description: "Đầu số tổng đài VoIP phổ biến tại TP.HCM thường gọi bất động sản, tài chính, mời vay (100.000 số)."
        ),
        VNSpamPreset(
            id: "vn-028888",
            prefix: "028888",
            title: "Tổng đài ảo TP.HCM (028888)",
            description: "Dải số VoIP TP.HCM hay dùng cho tổng đài chăm sóc/tiếp thị tự động (100.000 số)."
        ),
        VNSpamPreset(
            id: "vn-028999",
            prefix: "028999",
            title: "VoIP TP.HCM (028999)",
            description: "Đầu số cố định/VoIP khu vực TP.HCM thường xuyên gọi quảng cáo tự động (100.000 số)."
        ),
        VNSpamPreset(
            id: "vn-0598",
            prefix: "0598",
            title: "Di động Gmobile (0598)",
            description: "Dải số Gmobile hay xuất hiện SIM rác spam, lừa đảo hoặc gọi nhá máy (1.000.000 số)."
        ),
        VNSpamPreset(
            id: "vn-0599",
            prefix: "0599",
            title: "Di động Gmobile (0599)",
            description: "Dải số Gmobile thường gặp trong các cuộc gọi rác, quảng cáo dịch vụ (1.000.000 số)."
        ),
        VNSpamPreset(
            id: "vn-022573",
            prefix: "022573",
            title: "VoIP Hải Phòng (022573)",
            description: "Đầu số VoIP/tổng đài khu vực Hải Phòng hay dùng tiếp thị và gọi tự động (100.000 số)."
        ),
        VNSpamPreset(
            id: "vn-022273",
            prefix: "022273",
            title: "VoIP Bắc Ninh (022273)",
            description: "Đầu số VoIP/tổng đài khu vực Bắc Ninh thường gọi quảng cáo, mời dịch vụ (100.000 số)."
        ),
        VNSpamPreset(
            id: "vn-059",
            prefix: "059",
            title: "Toàn dải Gmobile (059 - Cảnh báo 10 triệu số)",
            description: "Cảnh báo: Chặn toàn bộ đầu số 059 chiếm 10.000.000 / 12.000.000 chỗ (5 kênh). Chỉ bật nếu bạn muốn chặn cả dải 059."
        )
    ]
}
