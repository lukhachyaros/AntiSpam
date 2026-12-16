import Foundation
import XCTest

final class PhoneRangeEngineTests: XCTestCase {
    // MARK: - 1. Pre-loaded Default Prefixes & Sharding

    func testDefaultFivePrefixesIndividualRanges() {
        let expectations: [(input: String, start: Int64, end: Int64, count: Int64, digits: Int, region: String)] = [
            ("02489", 842_489_000_000, 842_489_999_999, 1_000_000, 11, "Cố định Hà Nội"),
            ("02889", 842_889_000_000, 842_889_999_999, 1_000_000, 11, "Cố định TP.HCM"),
            ("025889", 842_588_900_000, 842_588_999_999, 100_000, 11, "Cố định Khánh Hòa"),
            ("02883", 842_883_000_000, 842_883_999_999, 1_000_000, 11, "Cố định TP.HCM"),
            ("02499", 842_499_000_000, 842_499_999_999, 1_000_000, 11, "Cố định Hà Nội")
        ]

        for item in expectations {
            let parsed = VNPhoneParser.parsePrefix(item.input)
            XCTAssertTrue(parsed.isValid, "Expected \(item.input) to be valid")
            XCTAssertNil(parsed.errorMessage)
            XCTAssertEqual(parsed.normalizedPrefix, item.input)
            XCTAssertEqual(parsed.totalDomesticDigits, item.digits)
            XCTAssertEqual(parsed.regionLabel, item.region)
            XCTAssertEqual(parsed.range, PhoneRange(start: item.start, end: item.end))
            XCTAssertEqual(parsed.range?.count, item.count)
        }
    }

    func testDefaultFivePrefixesNineAndSixShardDistributions() {
        let rules = ["02489", "02889", "025889", "02883", "02499"].map { PrefixRule(rawInput: $0) }

        // 1. Default iOS 27 safe profile: 9 shards x 460,000 entries = 4,140,000 capacity.
        let defaultSnapshot = BlockingSnapshot(
            maxEntriesPerShard: SnapshotStore.defaultMaxEntriesPerShard,
            rules: rules,
            whitelist: []
        )
        let defaultSummary = RangePartitioner.buildPlan(
            snapshot: defaultSnapshot,
            totalShards: SnapshotStore.defaultTotalShards
        )

        XCTAssertEqual(defaultSummary.shards.count, 9)
        XCTAssertEqual(defaultSummary.totalRequestedEntries, 4_100_000)
        XCTAssertEqual(defaultSummary.totalAssignedEntries, 4_100_000)
        XCTAssertEqual(defaultSummary.overflowEntries, 0)
        XCTAssertEqual(defaultSummary.appliedWhitelistCount, 0)
        XCTAssertEqual(defaultSummary.totalCapacity, 4_140_000)
        for idx in 0..<8 {
            XCTAssertEqual(defaultSummary.shards[idx].entryCount, 460_000)
        }
        XCTAssertEqual(defaultSummary.shards[8].entryCount, 420_000)
        assertStrictAscendingAndDisjoint(defaultSummary)

        // 2. Compact 6-channel backup profile: 6 shards x 685,000 entries = 4,110,000 capacity.
        let compact6Snapshot = BlockingSnapshot(
            maxEntriesPerShard: 685_000,
            rules: rules,
            whitelist: []
        )
        let compact6Summary = RangePartitioner.buildPlan(
            snapshot: compact6Snapshot,
            totalShards: 6
        )
        XCTAssertEqual(compact6Summary.shards.count, 6)
        XCTAssertEqual(compact6Summary.totalAssignedEntries, 4_100_000)
        XCTAssertEqual(compact6Summary.overflowEntries, 0)
        XCTAssertEqual(compact6Summary.totalCapacity, 4_110_000)
        for idx in 0..<5 {
            XCTAssertEqual(compact6Summary.shards[idx].entryCount, 685_000)
        }
        XCTAssertEqual(compact6Summary.shards[5].entryCount, 675_000)
        assertStrictAscendingAndDisjoint(compact6Summary)

        // 3. Legacy 2M/shard partitioning over 6 shards.
        let legacySnapshot = BlockingSnapshot(
            maxEntriesPerShard: 2_000_000,
            rules: rules,
            whitelist: []
        )
        let summary = RangePartitioner.buildPlan(
            snapshot: legacySnapshot,
            totalShards: 6
        )

        XCTAssertEqual(summary.shards.count, 6)
        XCTAssertEqual(summary.totalRequestedEntries, 4_100_000)
        XCTAssertEqual(summary.totalAssignedEntries, 4_100_000)
        XCTAssertEqual(summary.overflowEntries, 0)
        XCTAssertEqual(summary.appliedWhitelistCount, 0)
        XCTAssertEqual(summary.totalCapacity, 12_000_000)

        XCTAssertEqual(summary.shards[0].entryCount, 2_000_000)
        XCTAssertEqual(summary.shards[1].entryCount, 2_000_000)
        XCTAssertEqual(summary.shards[2].entryCount, 100_000)
        XCTAssertEqual(summary.shards[3].entryCount, 0)
        XCTAssertEqual(summary.shards[4].entryCount, 0)
        XCTAssertEqual(summary.shards[5].entryCount, 0)

        XCTAssertEqual(
            summary.shards[0].ranges,
            [
                PhoneRange(start: 842_489_000_000, end: 842_489_999_999),
                PhoneRange(start: 842_499_000_000, end: 842_499_999_999)
            ]
        )
        XCTAssertEqual(
            summary.shards[1].ranges,
            [
                PhoneRange(start: 842_588_900_000, end: 842_588_999_999),
                PhoneRange(start: 842_883_000_000, end: 842_883_999_999),
                PhoneRange(start: 842_889_000_000, end: 842_889_899_999)
            ]
        )
        XCTAssertEqual(
            summary.shards[2].ranges,
            [
                PhoneRange(start: 842_889_900_000, end: 842_889_999_999)
            ]
        )
        XCTAssertTrue(summary.shards[3].ranges.isEmpty)
        XCTAssertTrue(summary.shards[4].ranges.isEmpty)
        XCTAssertTrue(summary.shards[5].ranges.isEmpty)

        assertStrictAscendingAndDisjoint(summary)
    }

    // MARK: - 2. Mobile, Wildcard, Exact Number & Invalid Formats

    func testMobileAndWildcardParsingFormats() {
        let mobile059 = VNPhoneParser.parsePrefix("059")
        XCTAssertTrue(mobile059.isValid)
        XCTAssertEqual(mobile059.normalizedPrefix, "059")
        XCTAssertEqual(mobile059.totalDomesticDigits, 10)
        XCTAssertEqual(mobile059.domesticPattern, "059xxxxxxx")
        XCTAssertEqual(mobile059.e164Preview, "+84 59xxxxxxx")
        XCTAssertEqual(mobile059.regionLabel, "Di động Gmobile")
        XCTAssertEqual(mobile059.range, PhoneRange(start: 84_590_000_000, end: 84_599_999_999))
        XCTAssertEqual(mobile059.range?.count, 10_000_000)

        let mobile0598 = VNPhoneParser.parsePrefix("0598")
        XCTAssertTrue(mobile0598.isValid)
        XCTAssertEqual(mobile0598.normalizedPrefix, "0598")
        XCTAssertEqual(mobile0598.totalDomesticDigits, 10)
        XCTAssertEqual(mobile0598.range, PhoneRange(start: 84_598_000_000, end: 84_598_999_999))
        XCTAssertEqual(mobile0598.range?.count, 1_000_000)

        let wildcardX = VNPhoneParser.parsePrefix("02473xxxxxx")
        XCTAssertTrue(wildcardX.isValid)
        XCTAssertEqual(wildcardX.normalizedPrefix, "02473")
        XCTAssertEqual(wildcardX.totalDomesticDigits, 11)
        XCTAssertEqual(wildcardX.domesticPattern, "02473xxxxxx")
        XCTAssertEqual(wildcardX.range, PhoneRange(start: 842_473_000_000, end: 842_473_999_999))
        XCTAssertEqual(wildcardX.range?.count, 1_000_000)

        let wildcardFormatted = VNPhoneParser.parsePrefix("024 89** ****")
        XCTAssertTrue(wildcardFormatted.isValid)
        XCTAssertEqual(wildcardFormatted.normalizedPrefix, "02489")
        XCTAssertEqual(wildcardFormatted.range, PhoneRange(start: 842_489_000_000, end: 842_489_999_999))
        XCTAssertEqual(wildcardFormatted.range?.count, 1_000_000)

        let plus84 = VNPhoneParser.parsePrefix("+842489")
        XCTAssertTrue(plus84.isValid)
        XCTAssertEqual(plus84.normalizedPrefix, "02489")
        XCTAssertEqual(plus84.range, PhoneRange(start: 842_489_000_000, end: 842_489_999_999))

        let plain84 = VNPhoneParser.parsePrefix("842489")
        XCTAssertTrue(plain84.isValid)
        XCTAssertEqual(plain84.normalizedPrefix, "02489")
        XCTAssertEqual(plain84.range, PhoneRange(start: 842_489_000_000, end: 842_489_999_999))

        let mixedWildcards = VNPhoneParser.parsePrefix("0598###XXX")
        XCTAssertTrue(mixedWildcards.isValid)
        XCTAssertEqual(mixedWildcards.normalizedPrefix, "0598")
        XCTAssertEqual(mixedWildcards.range, PhoneRange(start: 84_598_000_000, end: 84_598_999_999))
    }

    func testExactElevenDigitLandlineAndTenDigitMobileNumbers() {
        let exactLandline = VNPhoneParser.parsePrefix("02489123456")
        XCTAssertTrue(exactLandline.isValid)
        XCTAssertEqual(exactLandline.normalizedPrefix, "02489123456")
        XCTAssertEqual(exactLandline.totalDomesticDigits, 11)
        XCTAssertEqual(exactLandline.domesticPattern, "02489123456")
        XCTAssertEqual(exactLandline.e164Preview, "+84 24 8912 3456")
        XCTAssertEqual(exactLandline.range, PhoneRange(start: 842_489_123_456, end: 842_489_123_456))
        XCTAssertEqual(exactLandline.range?.count, 1)

        let exactLandlineE164 = VNPhoneParser.parsePrefix("+84 24 8912 3456")
        XCTAssertTrue(exactLandlineE164.isValid)
        XCTAssertEqual(exactLandlineE164.range, PhoneRange(start: 842_489_123_456, end: 842_489_123_456))

        let exactMobile = VNPhoneParser.parsePrefix("0598123456")
        XCTAssertTrue(exactMobile.isValid)
        XCTAssertEqual(exactMobile.normalizedPrefix, "0598123456")
        XCTAssertEqual(exactMobile.totalDomesticDigits, 10)
        XCTAssertEqual(exactMobile.domesticPattern, "0598123456")
        XCTAssertEqual(exactMobile.e164Preview, "+84 598 123 456")
        XCTAssertEqual(exactMobile.range, PhoneRange(start: 84_598_123_456, end: 84_598_123_456))
        XCTAssertEqual(exactMobile.range?.count, 1)

        XCTAssertEqual(VNPhoneParser.normalizeSingleNumber("02489123456"), 842_489_123_456)
        XCTAssertEqual(VNPhoneParser.normalizeSingleNumber("+84 24-8912-3456"), 842_489_123_456)
        XCTAssertEqual(VNPhoneParser.normalizeSingleNumber("842489123456"), 842_489_123_456)
        XCTAssertEqual(VNPhoneParser.normalizeSingleNumber("0598123456"), 84_598_123_456)
    }

    func testInvalidPrefixAndSingleNumberInputs() {
        let invalidPrefixes = [
            "02",
            "",
            "   \t\n ",
            "abc",
            "024x89",
            "024*89",
            "024#89",
            "00842489",
            "+12489",
            "24+89",
            "xxx",
            "024891234567",
            "05981234567"
        ]

        for input in invalidPrefixes {
            let result = VNPhoneParser.parsePrefix(input)
            XCTAssertFalse(result.isValid, "Expected '\(input)' to be invalid")
            XCTAssertNil(result.range, "Expected nil range for invalid input '\(input)'")
            XCTAssertNotNil(result.errorMessage, "Expected errorMessage for '\(input)'")
        }

        XCTAssertFalse(VNPhoneParser.parsePrefix("02489", customDomesticLength: 7).isValid)
        XCTAssertFalse(VNPhoneParser.parsePrefix("02489", customDomesticLength: 14).isValid)

        let customResult = VNPhoneParser.parsePrefix("02489", customDomesticLength: 10)
        XCTAssertTrue(customResult.isValid)
        XCTAssertEqual(customResult.range, PhoneRange(start: 84_248_900_000, end: 84_248_999_999))

        XCTAssertNil(VNPhoneParser.normalizeSingleNumber(""))
        XCTAssertNil(VNPhoneParser.normalizeSingleNumber("02489xxxx"))
        XCTAssertNil(VNPhoneParser.normalizeSingleNumber("0012345678"))
        XCTAssertNil(VNPhoneParser.normalizeSingleNumber("+84012345678"))
        XCTAssertNil(VNPhoneParser.normalizeSingleNumber("12345"))
    }

    // MARK: - 3. Overlapping, Nested & Adjacent Range Merging

    func testOverlappingAndNestedRangesMergeWithoutDuplicates() {
        let rules = [
            PrefixRule(rawInput: "024891"),
            PrefixRule(rawInput: "02489"),
            PrefixRule(rawInput: "024890"),
            PrefixRule(rawInput: "+842489"),
            PrefixRule(rawInput: "02889", isEnabled: false)
        ]
        let snapshot = BlockingSnapshot(maxEntriesPerShard: 2_000_000, rules: rules)

        let summary = RangePartitioner.buildPlan(snapshot: snapshot, totalShards: 6)

        XCTAssertEqual(summary.totalRequestedEntries, 1_000_000)
        XCTAssertEqual(summary.totalAssignedEntries, 1_000_000)
        XCTAssertEqual(summary.overflowEntries, 0)
        XCTAssertEqual(
            summary.shards[0].ranges,
            [PhoneRange(start: 842_489_000_000, end: 842_489_999_999)]
        )
        XCTAssertEqual(summary.shards[0].entryCount, 1_000_000)
        for shardIndex in 1..<6 {
            XCTAssertEqual(summary.shards[shardIndex].entryCount, 0)
        }
        assertStrictAscendingAndDisjoint(summary)
    }

    func testAdjacentRangesMergeWhenNextStartEqualsCurrentEndPlusOne() {
        // 024890 -> 842489000000...842489099999
        // 024891 -> 842489100000...842489199999 (next.start == current.end + 1)
        // 024893 -> 842489300000...842489399999 (gap after 024891)
        let rules = [
            PrefixRule(rawInput: "024891"),
            PrefixRule(rawInput: "024893"),
            PrefixRule(rawInput: "024890")
        ]
        let snapshot = BlockingSnapshot(maxEntriesPerShard: 2_000_000, rules: rules)

        let summary = RangePartitioner.buildPlan(snapshot: snapshot, totalShards: 6)

        XCTAssertEqual(summary.totalAssignedEntries, 300_000)
        XCTAssertEqual(
            summary.shards[0].ranges,
            [
                PhoneRange(start: 842_489_000_000, end: 842_489_199_999),
                PhoneRange(start: 842_489_300_000, end: 842_489_399_999)
            ]
        )
        assertStrictAscendingAndDisjoint(summary)
    }

    // MARK: - 4. Whitelist Subtraction

    func testWhitelistSubtractionStartMiddleEndConsecutiveAndOutside() {
        let blockedRule = PrefixRule(rawInput: "02489")
        let whitelistEntries = [
            WhitelistEntry(rawNumber: "0901234567", note: "Outside below range"),
            WhitelistEntry(rawNumber: "842489000000", note: "Start boundary"),
            WhitelistEntry(rawNumber: "02489100000", note: "Consecutive A"),
            WhitelistEntry(rawNumber: "02489100001", note: "Consecutive B"),
            WhitelistEntry(rawNumber: "+842489500000", note: "Middle"),
            WhitelistEntry(rawNumber: "02489500000", note: "Duplicate middle"),
            WhitelistEntry(rawNumber: "842489999999", note: "End boundary"),
            WhitelistEntry(rawNumber: "02899123456", note: "Outside above range"),
            WhitelistEntry(rawNumber: "not-a-number", note: "Invalid ignored")
        ]

        let snapshot = BlockingSnapshot(
            maxEntriesPerShard: 2_000_000,
            rules: [blockedRule],
            whitelist: whitelistEntries
        )

        let summary = RangePartitioner.buildPlan(snapshot: snapshot, totalShards: 6)

        XCTAssertEqual(summary.appliedWhitelistCount, 5)
        XCTAssertEqual(summary.totalRequestedEntries, 999_995)
        XCTAssertEqual(summary.totalAssignedEntries, 999_995)
        XCTAssertEqual(summary.shards[0].entryCount, 999_995)
        XCTAssertEqual(
            summary.shards[0].ranges,
            [
                PhoneRange(start: 842_489_000_001, end: 842_489_099_999),
                PhoneRange(start: 842_489_100_002, end: 842_489_499_999),
                PhoneRange(start: 842_489_500_001, end: 842_489_999_998)
            ]
        )
        assertStrictAscendingAndDisjoint(summary)

        let whitelistedNumbers = [
            ("02489000000", Int64(842_489_000_000)),
            ("02489100000", Int64(842_489_100_000)),
            ("02489100001", Int64(842_489_100_001)),
            ("02489500000", Int64(842_489_500_000)),
            ("+842489999999", Int64(842_489_999_999)),
            ("0901234567", Int64(84_901_234_567))
        ]

        for (rawNumber, expectedE164) in whitelistedNumbers {
            let check = RangePartitioner.evaluateNumber(rawNumber, snapshot: snapshot, totalShards: 6)
            switch check {
            case let .whitelisted(_, normalizedE164):
                XCTAssertEqual(normalizedE164, expectedE164)
            default:
                XCTFail("Expected \(rawNumber) to evaluate as .whitelisted, got \(check)")
            }
        }

        let blockedNeighbors = [
            ("02489000001", Int64(842_489_000_001)),
            ("02489100002", Int64(842_489_100_002)),
            ("02489499999", Int64(842_489_499_999)),
            ("02489500001", Int64(842_489_500_001)),
            ("02489999998", Int64(842_489_999_998))
        ]

        for (rawNumber, expectedE164) in blockedNeighbors {
            let check = RangePartitioner.evaluateNumber(rawNumber, snapshot: snapshot, totalShards: 6)
            switch check {
            case let .blocked(matchingRules, shardIndex, normalizedE164):
                XCTAssertEqual(matchingRules, [blockedRule])
                XCTAssertEqual(shardIndex, 0)
                XCTAssertEqual(normalizedE164, expectedE164)
            default:
                XCTFail("Expected \(rawNumber) to evaluate as .blocked, got \(check)")
            }
        }
    }

    // MARK: - 5. Strict Ascending & Zero-Overlap Invariant Across Shards

    func testStrictAscendingAndZeroOverlapAcrossShardBoundaries() {
        let rules = ["02489", "024891", "02889", "025889", "02883", "02499", "0598"].map {
            PrefixRule(rawInput: $0)
        }
        let whitelist = [
            WhitelistEntry(rawNumber: "0598000000"),
            WhitelistEntry(rawNumber: "0598999999"),
            WhitelistEntry(rawNumber: "02489999999"),
            WhitelistEntry(rawNumber: "02588950000"),
            WhitelistEntry(rawNumber: "02889000000"),
            WhitelistEntry(rawNumber: "02889500000")
        ]
        // Case 1: Smaller shard cap (250,000) forces splits across shards with overflow.
        let smallCapSnapshot = BlockingSnapshot(
            maxEntriesPerShard: 250_000,
            rules: rules,
            whitelist: whitelist
        )
        let smallCapSummary = RangePartitioner.buildPlan(snapshot: smallCapSnapshot, totalShards: 6)

        XCTAssertEqual(smallCapSummary.appliedWhitelistCount, 6)
        XCTAssertEqual(smallCapSummary.totalCapacity, 1_500_000)
        XCTAssertEqual(smallCapSummary.totalAssignedEntries, 1_500_000)
        XCTAssertEqual(smallCapSummary.overflowEntries, 5_100_000 - 6 - 1_500_000)
        assertStrictAscendingAndDisjoint(smallCapSummary)

        // Case 2: 900,000 shard cap places all ranges and whitelist splits across all 6 shards.
        let fullSpanSnapshot = BlockingSnapshot(
            maxEntriesPerShard: 900_000,
            rules: rules,
            whitelist: whitelist
        )
        let fullSpanSummary = RangePartitioner.buildPlan(snapshot: fullSpanSnapshot, totalShards: 6)

        XCTAssertEqual(fullSpanSummary.appliedWhitelistCount, 6)
        XCTAssertEqual(fullSpanSummary.totalRequestedEntries, 5_099_994)
        XCTAssertEqual(fullSpanSummary.totalAssignedEntries, 5_099_994)
        XCTAssertEqual(fullSpanSummary.overflowEntries, 0)
        assertStrictAscendingAndDisjoint(fullSpanSummary)
    }

    // MARK: - 6. Capacity Overflow

    func testCapacityOverflowAndEvaluateNumberDistinction() {
        let rule059 = PrefixRule(rawInput: "059")
        let rule02489 = PrefixRule(rawInput: "02489")
        let rule02889 = PrefixRule(rawInput: "02889")
        let rule02499 = PrefixRule(rawInput: "02499")

        // Numeric E.164 order:
        // 059   (84_590_000_000...84_599_999_999, 10M) -> Shards 0..4 (2M each)
        // 02489 (842_489_000_000...842_489_999_999, 1M) -> Shard 5 (first 1M)
        // 02499 (842_499_000_000...842_499_999_999, 1M) -> Shard 5 (second 1M)
        // 02889 (842_889_000_000...842_889_999_999, 1M) -> Overflow (1M)
        let snapshot = BlockingSnapshot(
            maxEntriesPerShard: 2_000_000,
            rules: [rule059, rule02489, rule02889, rule02499],
            whitelist: []
        )

        let summary = RangePartitioner.buildPlan(snapshot: snapshot, totalShards: 6)

        XCTAssertEqual(summary.totalRequestedEntries, 13_000_000)
        XCTAssertEqual(summary.totalAssignedEntries, 12_000_000)
        XCTAssertEqual(summary.overflowEntries, 1_000_000)
        XCTAssertEqual(summary.totalCapacity, 12_000_000)
        for shard in summary.shards {
            XCTAssertEqual(shard.entryCount, 2_000_000)
        }
        assertStrictAscendingAndDisjoint(summary)

        let assignedMobileCheck = RangePartitioner.evaluateNumber("0591234567", snapshot: snapshot, totalShards: 6)
        switch assignedMobileCheck {
        case let .blocked(matchingRules, shardIndex, normalizedE164):
            XCTAssertEqual(matchingRules, [rule059])
            XCTAssertEqual(shardIndex, 0)
            XCTAssertEqual(normalizedE164, 84_591_234_567)
        default:
            XCTFail("Expected 0591234567 to be .blocked, got \(assignedMobileCheck)")
        }

        let assignedShard5Check = RangePartitioner.evaluateNumber("02489123456", snapshot: snapshot, totalShards: 6)
        switch assignedShard5Check {
        case let .blocked(matchingRules, shardIndex, normalizedE164):
            XCTAssertEqual(matchingRules, [rule02489])
            XCTAssertEqual(shardIndex, 5)
            XCTAssertEqual(normalizedE164, 842_489_123_456)
        default:
            XCTFail("Expected 02489123456 to be .blocked in shard 5, got \(assignedShard5Check)")
        }

        let overflowCheck = RangePartitioner.evaluateNumber("02889123456", snapshot: snapshot, totalShards: 6)
        switch overflowCheck {
        case let .overflowNotBlocked(matchingRules, normalizedE164):
            XCTAssertEqual(matchingRules, [rule02889])
            XCTAssertEqual(normalizedE164, 842_889_123_456)
        default:
            XCTFail("Expected 02889123456 to be .overflowNotBlocked, got \(overflowCheck)")
        }

        let allowedCheck = RangePartitioner.evaluateNumber("0901234567", snapshot: snapshot, totalShards: 6)
        XCTAssertEqual(allowedCheck, .allowed(normalizedE164: 84_901_234_567))

        let invalidCheck = RangePartitioner.evaluateNumber("abc", snapshot: snapshot, totalShards: 6)
        if case .invalid = invalidCheck {
            // Expected
        } else {
            XCTFail("Expected .invalid, got \(invalidCheck)")
        }
    }

    func testMaxEntriesPerShardClampingBounds() {
        let snapshotTooSmall = BlockingSnapshot(
            maxEntriesPerShard: 1_000,
            rules: [PrefixRule(rawInput: "02489")]
        )
        let smallSummary = RangePartitioner.buildPlan(snapshot: snapshotTooSmall, totalShards: 6)
        XCTAssertEqual(smallSummary.totalCapacity, 600_000)
        XCTAssertEqual(smallSummary.totalAssignedEntries, 600_000)
        XCTAssertEqual(smallSummary.overflowEntries, 400_000)

        let snapshotTooLarge = BlockingSnapshot(
            maxEntriesPerShard: 5_000_000,
            rules: [PrefixRule(rawInput: "059")]
        )
        let largeSummary = RangePartitioner.buildPlan(snapshot: snapshotTooLarge, totalShards: 6)
        XCTAssertEqual(largeSummary.totalCapacity, 12_000_000)
        XCTAssertEqual(largeSummary.shards[0].entryCount, 2_000_000)
    }

    // MARK: - 7. Bulk Prefix Parsing

    func testBulkPrefixParsingDeduplicatesPreservingOrder() {
        let parsed = VNPhoneParser.parseBulkPrefixes("02489, 02889, 025889,02883,02499\n02489")
        XCTAssertEqual(parsed, ["02489", "02889", "025889", "02883", "02499"])

        let mixedDelimiters = VNPhoneParser.parseBulkPrefixes("  02489 ; 02889\r\n\t059, 02489 ; ; ")
        XCTAssertEqual(mixedDelimiters, ["02489", "02889", "059"])

        XCTAssertEqual(VNPhoneParser.parseBulkPrefixes(" , ; \n\t "), [])
    }

    // MARK: - 8. Bundled default_rules.json Codable Round-Trip & pickNewest

    func testBundledDefaultRulesLoadAndCodableRoundTrip() throws {
        let testBundle = Bundle(for: PhoneRangeEngineTests.self)
        let snapshot = SnapshotStore.loadBundledDefault(bundle: testBundle)

        XCTAssertEqual(snapshot.schemaVersion, 1)
        XCTAssertEqual(snapshot.revision, 3)
        XCTAssertEqual(snapshot.maxEntriesPerShard, 460_000)
        XCTAssertTrue(snapshot.whitelist.isEmpty)
        XCTAssertEqual(snapshot.rules.count, 5)
        XCTAssertTrue(snapshot.rules.allSatisfy(\.isEnabled))
        XCTAssertEqual(
            snapshot.rules.map(\.rawInput),
            ["02489", "02889", "025889", "02883", "02499"]
        )

        let summary = RangePartitioner.buildPlan(
            snapshot: snapshot,
            totalShards: SnapshotStore.defaultTotalShards
        )
        XCTAssertEqual(summary.totalAssignedEntries, 4_100_000)
        XCTAssertEqual(summary.overflowEntries, 0)
        assertStrictAscendingAndDisjoint(summary)

        let encoded = try XCTUnwrap(SnapshotStore.encode(snapshot))
        let decoded = try XCTUnwrap(SnapshotStore.decode(encoded))
        XCTAssertEqual(decoded, snapshot)

        // Verify custom rules and whitelist also survive .iso8601 round-trip cleanly.
        let fixedDate = Date(timeIntervalSince1970: 1_765_929_600)
        let customSnapshot = BlockingSnapshot(
            schemaVersion: 1,
            revision: 7,
            updatedAt: fixedDate,
            maxEntriesPerShard: 1_500_000,
            rules: [
                PrefixRule(
                    id: UUID(),
                    rawInput: "02473",
                    note: "VoIP Test",
                    isEnabled: true,
                    customDomesticLength: 11,
                    createdAt: fixedDate
                )
            ],
            whitelist: [
                WhitelistEntry(id: UUID(), rawNumber: "02473000001", note: "Bank hotline")
            ]
        )
        let customEncoded = try XCTUnwrap(SnapshotStore.encode(customSnapshot))
        let customDecoded = try XCTUnwrap(SnapshotStore.decode(customEncoded))
        XCTAssertEqual(customDecoded, customSnapshot)
    }

    func testSnapshotStorePickNewest() {
        let baseDate = Date(timeIntervalSince1970: 1_765_929_600)
        let olderHigherRev = BlockingSnapshot(
            revision: 99,
            updatedAt: baseDate,
            rules: [PrefixRule(rawInput: "02489")]
        )
        let newerLowerRev = BlockingSnapshot(
            revision: 2,
            updatedAt: baseDate.addingTimeInterval(60),
            rules: [PrefixRule(rawInput: "02889")]
        )
        let sameDateHigherRev = BlockingSnapshot(
            revision: 100,
            updatedAt: baseDate,
            rules: [PrefixRule(rawInput: "02499")]
        )

        XCTAssertNil(SnapshotStore.pickNewest(nil, nil))
        XCTAssertEqual(SnapshotStore.pickNewest(olderHigherRev, nil), olderHigherRev)
        XCTAssertEqual(SnapshotStore.pickNewest(nil, newerLowerRev), newerLowerRev)

        // Newer timestamp always beats higher revision.
        XCTAssertEqual(SnapshotStore.pickNewest(olderHigherRev, newerLowerRev), newerLowerRev)
        XCTAssertEqual(SnapshotStore.pickNewest(newerLowerRev, olderHigherRev), newerLowerRev)

        // Identical timestamp falls back to higher revision.
        XCTAssertEqual(SnapshotStore.pickNewest(olderHigherRev, sameDateHigherRev), sameDateHigherRev)
        XCTAssertEqual(SnapshotStore.pickNewest(sameDateHigherRev, olderHigherRev), sameDateHigherRev)

        // Full tie returns lhs.
        let tieA = BlockingSnapshot(revision: 5, updatedAt: baseDate, rules: [PrefixRule(rawInput: "02489")])
        let tieB = BlockingSnapshot(revision: 5, updatedAt: baseDate, rules: [PrefixRule(rawInput: "02889")])
        XCTAssertEqual(SnapshotStore.pickNewest(tieA, tieB), tieA)
    }

    // MARK: - 9. P2 Remediation: 052 Vietnamobile, Unicode Whitespace, Hotlines & Custom Lengths

    func testVietnamobile052UnicodeWhitespaceAndHotlineNormalization() {
        let parsed052 = VNPhoneParser.parsePrefix("052")
        XCTAssertTrue(parsed052.isValid)
        XCTAssertEqual(parsed052.regionLabel, "Di động Vietnamobile")
        XCTAssertEqual(parsed052.totalDomesticDigits, 10)
        XCTAssertEqual(parsed052.range, PhoneRange(start: 84_520_000_000, end: 84_529_999_999))

        XCTAssertEqual(
            VNPhoneParser.normalizeSingleNumber("\u{202A}+84\u{00A0}24\u{00A0}8912\u{00A0}3456\u{202C}"),
            842_489_123_456
        )
        let nbspWildcard = VNPhoneParser.parsePrefix("024\u{00A0}89**")
        XCTAssertTrue(nbspWildcard.isValid)
        XCTAssertEqual(nbspWildcard.normalizedPrefix, "02489")

        XCTAssertEqual(VNPhoneParser.normalizeSingleNumber("19001000"), 8_419_001_000)
        XCTAssertEqual(VNPhoneParser.normalizeSingleNumber("1800 1091"), 8_418_001_091)
        XCTAssertEqual(VNPhoneParser.normalizeSingleNumber("+84 1900 123456"), 841_900_123_456)
        XCTAssertNil(VNPhoneParser.normalizeSingleNumber("190012"))

        let hotlineRule = PrefixRule(rawInput: "19001000")
        let hotlineSnapshot = BlockingSnapshot(rules: [hotlineRule])
        if case let .blocked(matchingRules, shardIndex, normalizedE164) = RangePartitioner.evaluateNumber(
            "1900 1000",
            snapshot: hotlineSnapshot,
            totalShards: 6
        ) {
            XCTAssertEqual(matchingRules, [hotlineRule])
            XCTAssertEqual(shardIndex, 0)
            XCTAssertEqual(normalizedE164, 8_419_001_000)
        } else {
            XCTFail("Expected 1900 1000 to be blocked")
        }

        let customLengthRule = PrefixRule(rawInput: "02489", customDomesticLength: 8)
        let customBlockedSnapshot = BlockingSnapshot(rules: [customLengthRule], whitelist: [])
        if case let .blocked(_, _, normalizedE164) = RangePartitioner.evaluateNumber(
            "02489123",
            snapshot: customBlockedSnapshot,
            totalShards: 6
        ) {
            XCTAssertEqual(normalizedE164, 842_489_123)
        } else {
            XCTFail("Expected custom length 8 number 02489123 to be blocked")
        }

        let customWhitelistedSnapshot = BlockingSnapshot(
            rules: [customLengthRule],
            whitelist: [WhitelistEntry(rawNumber: "02489123", note: "Custom length exception")]
        )
        if case let .whitelisted(_, normalizedE164) = RangePartitioner.evaluateNumber(
            "02489123",
            snapshot: customWhitelistedSnapshot,
            totalShards: 6
        ) {
            XCTAssertEqual(normalizedE164, 842_489_123)
        } else {
            XCTFail("Expected custom length 8 number 02489123 to be whitelisted")
        }
    }

    // MARK: - Helpers

    private func assertStrictAscendingAndDisjoint(
        _ summary: PartitionSummary,
        file: StaticString = #filePath,
        line: UInt = #line
    ) {
        var previousEnd: Int64?
        var computedTotal: Int64 = 0

        for shard in summary.shards {
            let shardSum = shard.ranges.reduce(Int64(0)) { $0 + $1.count }
            XCTAssertEqual(
                shard.entryCount,
                shardSum,
                "Shard \(shard.shardIndex) entryCount mismatch",
                file: file,
                line: line
            )
            computedTotal += shardSum

            for range in shard.ranges {
                XCTAssertLessThanOrEqual(
                    range.start,
                    range.end,
                    "Inverted range in shard \(shard.shardIndex): \(range.start)...\(range.end)",
                    file: file,
                    line: line
                )
                if let prevEnd = previousEnd {
                    XCTAssertLessThan(
                        prevEnd,
                        range.start,
                        "Expected strict ascending boundary \(prevEnd) < \(range.start) in shard \(shard.shardIndex)",
                        file: file,
                        line: line
                    )
                }
                previousEnd = range.end
            }
        }

        XCTAssertEqual(
            computedTotal,
            summary.totalAssignedEntries,
            "Assigned total mismatch",
            file: file,
            line: line
        )
        XCTAssertEqual(
            summary.totalAssignedEntries + summary.overflowEntries,
            summary.totalRequestedEntries,
            "Requested != assigned + overflow",
            file: file,
            line: line
        )
    }
}
