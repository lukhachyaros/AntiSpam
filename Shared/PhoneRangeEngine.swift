import Foundation

enum VNPhoneParser {
    private static let wildcardCharacters: Set<Character> = ["x", "X", "*", "#"]
    private static let ignoredSeparators: Set<Character> = [
        " ", "-", ".", "(", ")", "\t", "\n", "\r",
        "\u{00A0}", "\u{200B}", "\u{200E}", "\u{200F}",
        "\u{202A}", "\u{202C}", "\u{202F}", "\u{FEFF}"
    ]

    private static let areaCodes4: [String: String] = [
        "0203": "Cố định Quảng Ninh",
        "0204": "Cố định Bắc Giang",
        "0205": "Cố định Lạng Sơn",
        "0206": "Cố định Cao Bằng",
        "0207": "Cố định Tuyên Quang",
        "0208": "Cố định Thái Nguyên",
        "0209": "Cố định Bắc Kạn",
        "0210": "Cố định Phú Thọ",
        "0211": "Cố định Vĩnh Phúc",
        "0212": "Cố định Sơn La",
        "0213": "Cố định Lai Châu",
        "0214": "Cố định Lào Cai",
        "0215": "Cố định Điện Biên",
        "0216": "Cố định Yên Bái",
        "0218": "Cố định Hòa Bình",
        "0219": "Cố định Hà Giang",
        "0220": "Cố định Hải Dương",
        "0221": "Cố định Hưng Yên",
        "0222": "Cố định Bắc Ninh",
        "0225": "Cố định Hải Phòng",
        "0226": "Cố định Hà Nam",
        "0227": "Cố định Thái Bình",
        "0228": "Cố định Nam Định",
        "0229": "Cố định Ninh Bình",
        "0232": "Cố định Quảng Bình",
        "0233": "Cố định Quảng Trị",
        "0234": "Cố định Thừa Thiên Huế",
        "0235": "Cố định Quảng Nam",
        "0236": "Cố định Đà Nẵng",
        "0237": "Cố định Thanh Hóa",
        "0238": "Cố định Nghệ An",
        "0239": "Cố định Hà Tĩnh",
        "0251": "Cố định Đồng Nai",
        "0252": "Cố định Bình Thuận",
        "0254": "Cố định Bà Rịa - Vũng Tàu",
        "0255": "Cố định Quảng Ngãi",
        "0256": "Cố định Bình Định",
        "0257": "Cố định Phú Yên",
        "0258": "Cố định Khánh Hòa",
        "0259": "Cố định Ninh Thuận",
        "0260": "Cố định Kon Tum",
        "0261": "Cố định Đắk Nông",
        "0262": "Cố định Đắk Lắk",
        "0263": "Cố định Lâm Đồng",
        "0269": "Cố định Gia Lai",
        "0270": "Cố định Vĩnh Long",
        "0271": "Cố định Bình Phước",
        "0272": "Cố định Long An",
        "0273": "Cố định Tiền Giang",
        "0274": "Cố định Bình Dương",
        "0275": "Cố định Bến Tre",
        "0276": "Cố định Tây Ninh",
        "0277": "Cố định Đồng Tháp",
        "0290": "Cố định Cà Mau",
        "0291": "Cố định Bạc Liêu",
        "0292": "Cố định Cần Thơ",
        "0293": "Cố định Hậu Giang",
        "0294": "Cố định Trà Vinh",
        "0296": "Cố định An Giang",
        "0297": "Cố định Kiên Giang",
        "0299": "Cố định Sóc Trăng",
        "1800": "Tổng đài miễn cước (1800)",
        "1900": "Tổng đài dịch vụ (1900)"
    ]

    private static let areaAndMobileCodes3: [String: String] = [
        "024": "Cố định Hà Nội",
        "028": "Cố định TP.HCM",
        // Viettel
        "086": "Di động Viettel",
        "096": "Di động Viettel",
        "097": "Di động Viettel",
        "098": "Di động Viettel",
        "032": "Di động Viettel",
        "033": "Di động Viettel",
        "034": "Di động Viettel",
        "035": "Di động Viettel",
        "036": "Di động Viettel",
        "037": "Di động Viettel",
        "038": "Di động Viettel",
        "039": "Di động Viettel",
        // MobiFone
        "089": "Di động MobiFone",
        "090": "Di động MobiFone",
        "093": "Di động MobiFone",
        "070": "Di động MobiFone",
        "079": "Di động MobiFone",
        "077": "Di động MobiFone",
        "076": "Di động MobiFone",
        "078": "Di động MobiFone",
        // VinaPhone
        "088": "Di động VinaPhone",
        "091": "Di động VinaPhone",
        "094": "Di động VinaPhone",
        "083": "Di động VinaPhone",
        "084": "Di động VinaPhone",
        "085": "Di động VinaPhone",
        "081": "Di động VinaPhone",
        "082": "Di động VinaPhone",
        // Vietnamobile
        "092": "Di động Vietnamobile",
        "052": "Di động Vietnamobile",
        "056": "Di động Vietnamobile",
        "058": "Di động Vietnamobile",
        // Gmobile
        "099": "Di động Gmobile",
        "059": "Di động Gmobile",
        // MVNOs
        "087": "Di động ITelecom",
        "055": "Di động Wintel"
    ]

    static func parseRule(_ rule: PrefixRule) -> ParsedPrefixResult {
        parsePrefix(rule.rawInput, customDomesticLength: rule.customDomesticLength)
    }

    static func parsePrefix(_ rawInput: String, customDomesticLength: Int? = nil) -> ParsedPrefixResult {
        let cleaned = stripFormatting(rawInput)
        guard !cleaned.isEmpty else {
            return invalidPrefixResult("Vui lòng nhập đầu số cần chặn.")
        }

        for (offset, char) in cleaned.enumerated() {
            if char == "+" {
                guard offset == 0 else {
                    return invalidPrefixResult("Dấu '+' chỉ được phép đặt ở đầu chuỗi (vd: +842489).")
                }
            } else if !isASCIIDigit(char) && !wildcardCharacters.contains(char) {
                return invalidPrefixResult("Đầu số chỉ được chứa chữ số, tiền tố +84 và ký tự đại diện (x, *, #).")
            }
        }

        let domesticRaw: String
        if cleaned.hasPrefix("+") {
            guard cleaned.hasPrefix("+84") else {
                return invalidPrefixResult("Chỉ hỗ trợ đầu số Việt Nam (+84..., 84... hoặc 0...).")
            }
            domesticRaw = "0" + cleaned.dropFirst(3)
        } else if cleaned.hasPrefix("84") {
            domesticRaw = "0" + cleaned.dropFirst(2)
        } else {
            domesticRaw = cleaned
        }

        // Wildcards may only appear as a contiguous trailing suffix.
        let normalizedPrefix: String
        if let firstWildcardIdx = domesticRaw.firstIndex(where: { wildcardCharacters.contains($0) }) {
            let suffix = domesticRaw[firstWildcardIdx...]
            if suffix.contains(where: { !wildcardCharacters.contains($0) }) {
                return invalidPrefixResult("Ký tự đại diện (x, *, #) chỉ được đặt liên tiếp ở cuối đầu số (vd: 02489xxxx).")
            }
            normalizedPrefix = String(domesticRaw[..<firstWildcardIdx])
        } else {
            normalizedPrefix = domesticRaw
        }

        guard !normalizedPrefix.isEmpty else {
            return invalidPrefixResult("Cần ít nhất 3 chữ số đầu cố định (vd: 024, 059).")
        }

        if normalizedPrefix.hasPrefix("00") {
            return invalidPrefixResult("Đầu số không hợp lệ (không bắt đầu bằng 00).")
        }

        let isHotline = normalizedPrefix.hasPrefix("1800") || normalizedPrefix.hasPrefix("1900")
        guard normalizedPrefix.hasPrefix("0") || isHotline else {
            return invalidPrefixResult("Đầu số Việt Nam phải bắt đầu bằng 0, +84, 84 hoặc tổng đài 1800/1900.")
        }

        guard normalizedPrefix.count >= 3 else {
            return invalidPrefixResult("Đầu số quá ngắn (cần tối thiểu 3 chữ số như 024 hoặc 059 để tránh chặn nhầm quá rộng).")
        }

        let totalDomesticDigits: Int
        if let custom = customDomesticLength {
            guard (8...13).contains(custom) else {
                return invalidPrefixResult("Độ dài số nội địa tùy chỉnh phải từ 8 đến 13 chữ số.")
            }
            totalDomesticDigits = custom
        } else if normalizedPrefix.hasPrefix("02") {
            totalDomesticDigits = 11
        } else if isMobilePrefix(normalizedPrefix) {
            totalDomesticDigits = 10
        } else if isHotline {
            if (8...11).contains(normalizedPrefix.count) {
                totalDomesticDigits = normalizedPrefix.count
            } else {
                return invalidPrefixResult("Đầu số tổng đài 1800/1900 có thể dài 8 hoặc 10 số. Vui lòng bật 'Tùy chỉnh độ dài số' (8–13 số).")
            }
        } else {
            return invalidPrefixResult("Đầu số không thuộc dải cố định (02) hay di động (03/05/07/08/09). Vui lòng bật 'Tùy chỉnh độ dài số' (8–13 số).")
        }

        guard normalizedPrefix.count <= totalDomesticDigits else {
            return invalidPrefixResult("Đầu số '\(normalizedPrefix)' dài \(normalizedPrefix.count) chữ số, vượt quá tổng độ dài \(totalDomesticDigits) số.")
        }

        let remainingDigits = totalDomesticDigits - normalizedPrefix.count
        let e164Prefix = normalizedPrefix.hasPrefix("0")
            ? ("84" + normalizedPrefix.dropFirst())
            : ("84" + normalizedPrefix)

        let startString = e164Prefix + String(repeating: "0", count: remainingDigits)
        let endString = e164Prefix + String(repeating: "9", count: remainingDigits)

        guard let start = Int64(startString), let end = Int64(endString) else {
            return invalidPrefixResult("Không thể tính dải số CallKit hợp lệ từ đầu số đã nhập.")
        }

        let domesticPattern = normalizedPrefix + String(repeating: "x", count: remainingDigits)
        let e164Preview: String
        if remainingDigits == 0 {
            e164Preview = formatE164Display(start)
        } else {
            let nationalPrefix = String(e164Prefix.dropFirst(2))
            e164Preview = "+84 \(nationalPrefix)\(String(repeating: "x", count: remainingDigits))"
        }

        return ParsedPrefixResult(
            isValid: true,
            normalizedPrefix: normalizedPrefix,
            domesticPattern: domesticPattern,
            e164Preview: e164Preview,
            regionLabel: regionDescription(forDomesticPrefix: normalizedPrefix),
            totalDomesticDigits: totalDomesticDigits,
            range: PhoneRange(start: start, end: end),
            errorMessage: nil
        )
    }

    static func normalizeSingleNumber(_ raw: String) -> Int64? {
        let cleaned = stripFormatting(raw)
        guard !cleaned.isEmpty else { return nil }

        let digitsAfterCountry: String
        if cleaned.hasPrefix("+84") {
            digitsAfterCountry = String(cleaned.dropFirst(3))
        } else if cleaned.hasPrefix("84") {
            digitsAfterCountry = String(cleaned.dropFirst(2))
        } else if cleaned.hasPrefix("0") {
            digitsAfterCountry = String(cleaned.dropFirst(1))
        } else if cleaned.hasPrefix("1800") || cleaned.hasPrefix("1900") {
            digitsAfterCountry = cleaned
        } else {
            return nil
        }

        guard !digitsAfterCountry.isEmpty,
              !digitsAfterCountry.hasPrefix("0"),
              digitsAfterCountry.allSatisfy(isASCIIDigit)
        else {
            return nil
        }

        if digitsAfterCountry.hasPrefix("1800") || digitsAfterCountry.hasPrefix("1900") {
            guard (8...11).contains(digitsAfterCountry.count) else {
                return nil
            }
            return Int64("84" + digitsAfterCountry)
        }

        let e164String = "84" + digitsAfterCountry
        guard (9...14).contains(e164String.count) else {
            return nil
        }

        return Int64(e164String)
    }

    static func formatE164Display(_ number: Int64) -> String {
        let raw = String(number)
        guard raw.hasPrefix("84"), raw.count >= 10 else {
            return "+\(raw)"
        }

        let national = String(raw.dropFirst(2))
        if (national.hasPrefix("24") || national.hasPrefix("28")), national.count == 10 {
            let p1 = national.prefix(2)
            let p2 = national.dropFirst(2).prefix(4)
            let p3 = national.dropFirst(6)
            return "+84 \(p1) \(p2) \(p3)"
        }

        if national.hasPrefix("2"), national.count == 10 {
            let p1 = national.prefix(3)
            let p2 = national.dropFirst(3).prefix(3)
            let p3 = national.dropFirst(6)
            return "+84 \(p1) \(p2) \(p3)"
        }

        if national.count == 9 {
            let p1 = national.prefix(3)
            let p2 = national.dropFirst(3).prefix(3)
            let p3 = national.dropFirst(6)
            return "+84 \(p1) \(p2) \(p3)"
        }

        return "+84 \(national)"
    }

    static func parseBulkPrefixes(_ text: String) -> [String] {
        let separators = CharacterSet.whitespacesAndNewlines.union(CharacterSet(charactersIn: ",;"))
        let components = text.components(separatedBy: separators)
        var seen = Set<String>()
        var result: [String] = []

        for item in components {
            let trimmed = item.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !trimmed.isEmpty else { continue }
            if seen.insert(trimmed).inserted {
                result.append(trimmed)
            }
        }
        return result
    }

    static func regionDescription(forDomesticPrefix digits: String) -> String {
        let cleaned = stripFormatting(digits)
        let domestic: String
        if cleaned.hasPrefix("+84") {
            domestic = "0" + cleaned.dropFirst(3)
        } else if cleaned.hasPrefix("84") {
            domestic = "0" + cleaned.dropFirst(2)
        } else {
            domestic = cleaned
        }

        if domestic.count >= 4 {
            let prefix4 = String(domestic.prefix(4))
            if let match = areaCodes4[prefix4] {
                return match
            }
        }

        if domestic.count >= 3 {
            let prefix3 = String(domestic.prefix(3))
            if let match = areaAndMobileCodes3[prefix3] {
                return match
            }
        }

        if domestic.hasPrefix("02") {
            return "Cố định / VoIP"
        }

        if isMobilePrefix(domestic) {
            return "Di động Việt Nam"
        }

        if domestic.hasPrefix("1800") {
            return "Tổng đài miễn cước (1800)"
        }

        if domestic.hasPrefix("1900") {
            return "Tổng đài dịch vụ (1900)"
        }

        return "Đầu số tùy chỉnh"
    }

    // MARK: - Helpers

    private static func stripFormatting(_ raw: String) -> String {
        String(raw.filter { !$0.isWhitespace && !ignoredSeparators.contains($0) })
    }

    private static func isASCIIDigit(_ char: Character) -> Bool {
        char >= "0" && char <= "9"
    }

    private static func isMobilePrefix(_ domestic: String) -> Bool {
        domestic.hasPrefix("03")
            || domestic.hasPrefix("05")
            || domestic.hasPrefix("07")
            || domestic.hasPrefix("08")
            || domestic.hasPrefix("09")
    }

    private static func invalidPrefixResult(_ message: String) -> ParsedPrefixResult {
        ParsedPrefixResult(
            isValid: false,
            normalizedPrefix: "",
            domesticPattern: "",
            e164Preview: "",
            regionLabel: "",
            totalDomesticDigits: 0,
            range: nil,
            errorMessage: message
        )
    }
}

enum RangePartitioner {
    static let minimumEntriesPerShard = 100_000
    static let maximumEntriesPerShard = 2_000_000

    static func buildPlan(snapshot: BlockingSnapshot, totalShards: Int) -> PartitionSummary {
        let shardCount = max(1, totalShards)
        let perShardCap = Int64(
            min(
                max(snapshot.maxEntriesPerShard, minimumEntriesPerShard),
                maximumEntriesPerShard
            )
        )
        let totalCapacity = Int64(shardCount) * perShardCap

        // 1. Collect valid ranges from enabled rules.
        let rawRanges: [PhoneRange] = snapshot.rules.compactMap { rule in
            guard rule.isEnabled else { return nil }
            let parsed = VNPhoneParser.parseRule(rule)
            guard parsed.isValid, let range = parsed.range, range.count > 0 else { return nil }
            return range
        }

        // 2. Sort ascending and merge overlapping or adjacent intervals.
        let sortedRanges = rawRanges.sorted { lhs, rhs in
            if lhs.start != rhs.start {
                return lhs.start < rhs.start
            }
            return lhs.end < rhs.end
        }

        var mergedRanges: [PhoneRange] = []
        mergedRanges.reserveCapacity(sortedRanges.count)
        for range in sortedRanges {
            if let last = mergedRanges.last, range.start <= last.end + 1 {
                mergedRanges[mergedRanges.count - 1] = PhoneRange(
                    start: last.start,
                    end: max(last.end, range.end)
                )
            } else {
                mergedRanges.append(range)
            }
        }

        // 3. Subtract unique normalized whitelist numbers via two-pointer sweep.
        let uniqueWhitelist = Array(
            Set(snapshot.whitelist.compactMap { VNPhoneParser.normalizeSingleNumber($0.rawNumber) })
        ).sorted()

        var effectiveRanges: [PhoneRange] = []
        effectiveRanges.reserveCapacity(mergedRanges.count + uniqueWhitelist.count)
        var appliedWhitelistCount = 0
        var whitelistIndex = 0

        for range in mergedRanges {
            while whitelistIndex < uniqueWhitelist.count && uniqueWhitelist[whitelistIndex] < range.start {
                whitelistIndex += 1
            }

            var cursor = range.start
            while whitelistIndex < uniqueWhitelist.count && uniqueWhitelist[whitelistIndex] <= range.end {
                let whitelisted = uniqueWhitelist[whitelistIndex]
                appliedWhitelistCount += 1
                if whitelisted > cursor {
                    effectiveRanges.append(PhoneRange(start: cursor, end: whitelisted - 1))
                }
                cursor = whitelisted + 1
                whitelistIndex += 1
            }

            if cursor <= range.end {
                effectiveRanges.append(PhoneRange(start: cursor, end: range.end))
            }
        }

        let totalRequestedEntries = effectiveRanges.reduce(Int64(0)) { $0 + $1.count }

        // 4. Partition sequentially across shards without exceeding perShardCap.
        var shardRanges: [[PhoneRange]] = Array(repeating: [], count: shardCount)
        var shardCounts: [Int64] = Array(repeating: 0, count: shardCount)
        var currentShard = 0
        var totalAssignedEntries: Int64 = 0
        var overflowEntries: Int64 = 0

        for range in effectiveRanges {
            var cursor = range.start
            while cursor <= range.end {
                if currentShard >= shardCount {
                    overflowEntries += (range.end - cursor + 1)
                    break
                }

                let remainingCap = perShardCap - shardCounts[currentShard]
                if remainingCap <= 0 {
                    currentShard += 1
                    continue
                }

                let availableInRange = range.end - cursor + 1
                let take = min(availableInRange, remainingCap)
                let sliceEnd = cursor + take - 1

                shardRanges[currentShard].append(PhoneRange(start: cursor, end: sliceEnd))
                shardCounts[currentShard] += take
                totalAssignedEntries += take
                cursor = sliceEnd + 1

                if shardCounts[currentShard] >= perShardCap {
                    currentShard += 1
                }
            }
        }

        let shards = (0..<shardCount).map { idx in
            ShardPlan(
                shardIndex: idx,
                ranges: shardRanges[idx],
                entryCount: shardCounts[idx]
            )
        }

        return PartitionSummary(
            shards: shards,
            totalRequestedEntries: totalRequestedEntries,
            totalAssignedEntries: totalAssignedEntries,
            overflowEntries: overflowEntries,
            appliedWhitelistCount: appliedWhitelistCount,
            totalCapacity: totalCapacity
        )
    }

    static func evaluateNumber(
        _ raw: String,
        snapshot: BlockingSnapshot,
        totalShards: Int
    ) -> NumberCheckResult {
        guard let e164 = VNPhoneParser.normalizeSingleNumber(raw) else {
            return .invalid("Số điện thoại không hợp lệ. Nhập số Việt Nam bắt đầu bằng 0, +84, 84 hoặc tổng đài 1800/1900.")
        }

        if let whitelistEntry = snapshot.whitelist.first(where: {
            VNPhoneParser.normalizeSingleNumber($0.rawNumber) == e164
        }) {
            return .whitelisted(entry: whitelistEntry, normalizedE164: e164)
        }

        let matchingRules = snapshot.rules.filter { rule in
            guard rule.isEnabled else { return false }
            let parsed = VNPhoneParser.parseRule(rule)
            guard parsed.isValid, let range = parsed.range else { return false }
            return e164 >= range.start && e164 <= range.end
        }

        guard !matchingRules.isEmpty else {
            return .allowed(normalizedE164: e164)
        }

        let summary = buildPlan(snapshot: snapshot, totalShards: totalShards)
        for shard in summary.shards where contains(e164, inSortedRanges: shard.ranges) {
            return .blocked(
                matchingRules: matchingRules,
                shardIndex: shard.shardIndex,
                normalizedE164: e164
            )
        }

        return .overflowNotBlocked(matchingRules: matchingRules, normalizedE164: e164)
    }

    private static func contains(_ target: Int64, inSortedRanges ranges: [PhoneRange]) -> Bool {
        var low = 0
        var high = ranges.count - 1
        while low <= high {
            let mid = low + (high - low) / 2
            let range = ranges[mid]
            if target < range.start {
                high = mid - 1
            } else if target > range.end {
                low = mid + 1
            } else {
                return true
            }
        }
        return false
    }
}
