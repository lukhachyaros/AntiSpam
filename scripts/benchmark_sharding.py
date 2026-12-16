#!/usr/bin/env python3
"""CallKit sharding stress benchmark and invariant verification for VNSpamShield.

Independently models VNSpamShield's prefix-to-E.164 Int64 expansion, interval
sorting/merging, whitelist hole subtraction, and sequential partitioning across
6 Call Directory Extensions, then runs and verifies four benchmark scenarios.
"""

from __future__ import annotations

import json
import random
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

TOTAL_SHARDS = 6
MIN_ENTRIES_PER_SHARD = 100_000
MAX_ENTRIES_PER_SHARD = 2_000_000
INT64_MAX = (1 << 63) - 1

DEFAULT_FIVE_PREFIXES = ["02489", "02889", "025889", "02883", "02499"]
MOBILE_TWO_DIGIT_PREFIXES = ("03", "05", "07", "08", "09")
SEPARATORS_RE = re.compile(r"[\s\-.\(\)]+")
TRAILING_WILDCARDS_RE = re.compile(r"([xX*#]+)$")
PREFIX_BODY_RE = re.compile(r"^[0-9]+[xX*#]*$")


@dataclass(frozen=True, slots=True)
class PhoneRange:
    """Closed E.164 Int64 interval [start, end]."""

    start: int
    end: int

    @property
    def count(self) -> int:
        return self.end - self.start + 1 if self.end >= self.start else 0


@dataclass(frozen=True, slots=True)
class ParsedPrefix:
    """Result of expanding a Vietnamese domestic/+84/84 prefix into E.164 bounds."""

    raw_input: str
    is_valid: bool
    normalized_prefix: str
    domestic_digits: int
    phone_range: PhoneRange | None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class ShardPlan:
    """Partitioned interval schedule assigned to one Call Directory Extension."""

    shard_index: int
    ranges: list[PhoneRange]
    entry_count: int


@dataclass(frozen=True, slots=True)
class PartitionSummary:
    """Complete sharding output and per-stage execution timings."""

    shards: list[ShardPlan]
    total_requested_entries: int
    total_assigned_entries: int
    overflow_entries: int
    applied_whitelist_count: int
    total_capacity: int
    timings_ms: dict[str, float]


@dataclass(frozen=True, slots=True)
class InvariantReport:
    """Verification status across interval proofs and optional full-stream scans."""

    passed: bool
    checked_shards: int
    checked_ranges: int
    checked_stream_entries: int
    min_entry: int | None
    max_entry: int | None
    errors: list[str]


def _strip_separators(raw: str) -> str:
    return SEPARATORS_RE.sub("", raw)


def parse_prefix(raw_input: str, custom_domestic_length: int | None = None) -> ParsedPrefix:
    """Normalize a Vietnamese prefix and expand trailing digits to an E.164 Int64 range."""
    cleaned = _strip_separators(raw_input)
    if not cleaned:
        return ParsedPrefix(raw_input, False, "", 0, None, "Empty prefix")

    if cleaned.startswith("+"):
        if not cleaned.startswith("+84"):
            return ParsedPrefix(raw_input, False, "", 0, None, "Only +84 country code is supported")
        domestic_raw = "0" + cleaned[3:]
    elif cleaned.startswith("84"):
        domestic_raw = "0" + cleaned[2:]
    else:
        domestic_raw = cleaned

    if not PREFIX_BODY_RE.match(domestic_raw):
        return ParsedPrefix(
            raw_input,
            False,
            "",
            0,
            None,
            "Prefix may only contain digits and trailing wildcards (x, *, #)",
        )

    normalized_prefix = TRAILING_WILDCARDS_RE.sub("", domestic_raw)
    if len(normalized_prefix) < 3 or normalized_prefix.startswith("00"):
        return ParsedPrefix(raw_input, False, "", 0, None, "Prefix too short or starts with 00")

    is_hotline = normalized_prefix.startswith(("1800", "1900"))
    if not (normalized_prefix.startswith("0") or is_hotline):
        return ParsedPrefix(raw_input, False, "", 0, None, "Must start with 0, +84, 84, or 1800/1900")

    if custom_domestic_length is not None:
        if not (8 <= custom_domestic_length <= 13):
            return ParsedPrefix(raw_input, False, "", 0, None, "Custom length must be 8..13")
        domestic_digits = custom_domestic_length
    elif normalized_prefix.startswith("02"):
        domestic_digits = 11
    elif normalized_prefix.startswith(MOBILE_TWO_DIGIT_PREFIXES):
        domestic_digits = 10
    elif is_hotline and 8 <= len(normalized_prefix) <= 11:
        domestic_digits = len(normalized_prefix)
    else:
        return ParsedPrefix(raw_input, False, "", 0, None, "Unsupported Vietnamese prefix family")

    if len(normalized_prefix) > domestic_digits:
        return ParsedPrefix(raw_input, False, "", 0, None, "Prefix exceeds domestic digit length")

    remaining = domestic_digits - len(normalized_prefix)
    e164_prefix = (
        "84" + normalized_prefix[1:] if normalized_prefix.startswith("0") else "84" + normalized_prefix
    )
    start = int(e164_prefix + ("0" * remaining))
    end = int(e164_prefix + ("9" * remaining))
    if not (0 < start <= end <= INT64_MAX):
        return ParsedPrefix(raw_input, False, "", 0, None, "Range outside signed Int64 bounds")

    return ParsedPrefix(
        raw_input=raw_input,
        is_valid=True,
        normalized_prefix=normalized_prefix,
        domestic_digits=domestic_digits,
        phone_range=PhoneRange(start=start, end=end),
    )


def normalize_single_number(raw: str) -> int | None:
    """Normalize a single Vietnamese phone number into E.164 Int64 (10-12 digits)."""
    cleaned = _strip_separators(raw)
    if not cleaned:
        return None

    if cleaned.startswith("+84"):
        digits_after_cc = cleaned[3:]
    elif cleaned.startswith("84"):
        digits_after_cc = cleaned[2:]
    elif cleaned.startswith("0"):
        digits_after_cc = cleaned[1:]
    else:
        return None

    if not digits_after_cc or digits_after_cc.startswith("0") or not digits_after_cc.isdigit():
        return None

    e164_str = "84" + digits_after_cc
    if not (10 <= len(e164_str) <= 12):
        return None

    value = int(e164_str)
    return value if 0 < value <= INT64_MAX else None


def merge_intervals(ranges: Iterable[PhoneRange]) -> list[PhoneRange]:
    """Sort ascending and coalesce overlapping or directly adjacent closed intervals."""
    sorted_ranges = sorted(
        (r for r in ranges if r.count > 0),
        key=lambda r: (r.start, r.end),
    )
    merged: list[PhoneRange] = []
    for rng in sorted_ranges:
        if merged and rng.start <= merged[-1].end + 1:
            merged[-1] = PhoneRange(start=merged[-1].start, end=max(merged[-1].end, rng.end))
        else:
            merged.append(rng)
    return merged


def subtract_whitelist(
    merged_ranges: list[PhoneRange],
    unique_sorted_whitelist: list[int],
) -> tuple[list[PhoneRange], int]:
    """Carve sorted whitelist numbers out of disjoint sorted ranges via two-pointer sweep."""
    effective: list[PhoneRange] = []
    applied_count = 0
    w_idx = 0
    w_len = len(unique_sorted_whitelist)

    for rng in merged_ranges:
        while w_idx < w_len and unique_sorted_whitelist[w_idx] < rng.start:
            w_idx += 1

        cursor = rng.start
        while w_idx < w_len and unique_sorted_whitelist[w_idx] <= rng.end:
            whitelisted = unique_sorted_whitelist[w_idx]
            applied_count += 1
            if whitelisted > cursor:
                effective.append(PhoneRange(start=cursor, end=whitelisted - 1))
            cursor = whitelisted + 1
            w_idx += 1

        if cursor <= rng.end:
            effective.append(PhoneRange(start=cursor, end=rng.end))

    return effective, applied_count


def partition_into_shards(
    effective_ranges: list[PhoneRange],
    total_shards: int = TOTAL_SHARDS,
    max_entries_per_shard: int = MAX_ENTRIES_PER_SHARD,
) -> tuple[list[ShardPlan], int, int]:
    """Split disjoint sorted ranges sequentially across fixed-capacity CallKit shards."""
    shard_count = max(1, total_shards)
    per_shard_cap = min(max(max_entries_per_shard, MIN_ENTRIES_PER_SHARD), MAX_ENTRIES_PER_SHARD)

    shard_ranges: list[list[PhoneRange]] = [[] for _ in range(shard_count)]
    shard_counts: list[int] = [0] * shard_count
    current_shard = 0
    total_assigned = 0
    overflow = 0

    for rng in effective_ranges:
        cursor = rng.start
        while cursor <= rng.end:
            if current_shard >= shard_count:
                overflow += rng.end - cursor + 1
                break

            remaining_cap = per_shard_cap - shard_counts[current_shard]
            if remaining_cap <= 0:
                current_shard += 1
                continue

            available = rng.end - cursor + 1
            take = min(available, remaining_cap)
            slice_end = cursor + take - 1

            shard_ranges[current_shard].append(PhoneRange(start=cursor, end=slice_end))
            shard_counts[current_shard] += take
            total_assigned += take
            cursor = slice_end + 1

            if shard_counts[current_shard] >= per_shard_cap:
                current_shard += 1

    shards = [
        ShardPlan(shard_index=idx, ranges=shard_ranges[idx], entry_count=shard_counts[idx])
        for idx in range(shard_count)
    ]
    return shards, total_assigned, overflow


def build_partition_plan(
    prefixes: list[str],
    whitelist_raw: Iterable[str | int],
    total_shards: int = TOTAL_SHARDS,
    max_entries_per_shard: int = MAX_ENTRIES_PER_SHARD,
) -> tuple[PartitionSummary, list[PhoneRange], list[PhoneRange], list[int]]:
    """Run the full pipeline and return summary plus intermediate invariants artifacts."""
    t0 = time.perf_counter()
    raw_ranges: list[PhoneRange] = []
    for item in prefixes:
        parsed = parse_prefix(item)
        if not parsed.is_valid or parsed.phone_range is None:
            raise ValueError(f"Invalid prefix {item!r}: {parsed.error}")
        raw_ranges.append(parsed.phone_range)
    t1 = time.perf_counter()

    merged_ranges = merge_intervals(raw_ranges)
    t2 = time.perf_counter()

    normalized_wl: set[int] = set()
    for entry in whitelist_raw:
        if isinstance(entry, int):
            if 0 < entry <= INT64_MAX:
                normalized_wl.add(entry)
        else:
            norm = normalize_single_number(entry)
            if norm is not None:
                normalized_wl.add(norm)
    unique_whitelist = sorted(normalized_wl)

    effective_ranges, applied_wl = subtract_whitelist(merged_ranges, unique_whitelist)
    total_requested = sum(r.count for r in effective_ranges)
    t3 = time.perf_counter()

    per_shard_cap = min(max(max_entries_per_shard, MIN_ENTRIES_PER_SHARD), MAX_ENTRIES_PER_SHARD)
    shards, total_assigned, overflow = partition_into_shards(
        effective_ranges,
        total_shards=total_shards,
        max_entries_per_shard=per_shard_cap,
    )
    t4 = time.perf_counter()

    summary = PartitionSummary(
        shards=shards,
        total_requested_entries=total_requested,
        total_assigned_entries=total_assigned,
        overflow_entries=overflow,
        applied_whitelist_count=applied_wl,
        total_capacity=max(1, total_shards) * per_shard_cap,
        timings_ms={
            "parse_ms": (t1 - t0) * 1000.0,
            "merge_ms": (t2 - t1) * 1000.0,
            "whitelist_ms": (t3 - t2) * 1000.0,
            "partition_ms": (t4 - t3) * 1000.0,
            "total_ms": (t4 - t0) * 1000.0,
        },
    )
    return summary, raw_ranges, merged_ranges, unique_whitelist


def _ranges_contained_in_merged(shard_ranges: list[PhoneRange], merged_rules: list[PhoneRange]) -> bool:
    """Two-pointer proof that every assigned interval lies inside merged_rules."""
    m_idx = 0
    m_len = len(merged_rules)
    for sr in shard_ranges:
        while m_idx < m_len and merged_rules[m_idx].end < sr.start:
            m_idx += 1
        if m_idx >= m_len or sr.start < merged_rules[m_idx].start or sr.end > merged_rules[m_idx].end:
            return False
    return True


def _no_whitelist_overlap(all_shard_ranges: list[PhoneRange], unique_whitelist: list[int]) -> list[int]:
    """Two-pointer scan verifying zero whitelisted numbers occur inside any assigned range."""
    leaks: list[int] = []
    w_idx = 0
    w_len = len(unique_whitelist)
    for sr in all_shard_ranges:
        while w_idx < w_len and unique_whitelist[w_idx] < sr.start:
            w_idx += 1
        while w_idx < w_len and unique_whitelist[w_idx] <= sr.end:
            leaks.append(unique_whitelist[w_idx])
            w_idx += 1
    return leaks


def verify_invariants(
    summary: PartitionSummary,
    merged_rules: list[PhoneRange],
    unique_whitelist: list[int],
    per_shard_cap: int,
    verify_full_stream: bool = False,
) -> InvariantReport:
    """Verify strict ascending order, zero overlaps, zero whitelist leaks, and capacity math."""
    errors: list[str] = []
    all_assigned_ranges: list[PhoneRange] = []
    global_prev_end = -1
    min_entry: int | None = None
    max_entry: int | None = None
    checked_ranges = 0

    for shard in summary.shards:
        if shard.entry_count < 0 or shard.entry_count > per_shard_cap:
            errors.append(f"Shard {shard.shard_index} entry_count={shard.entry_count} outside 0..{per_shard_cap}")

        shard_sum = 0
        shard_prev_end = -1
        for rng in shard.ranges:
            checked_ranges += 1
            if not (0 < rng.start <= rng.end <= INT64_MAX):
                errors.append(f"Invalid interval {rng} in shard {shard.shard_index}")
                continue
            if rng.start <= shard_prev_end:
                errors.append(
                    f"Within-shard order/overlap violation in shard {shard.shard_index}: "
                    f"start={rng.start} <= prev_end={shard_prev_end}"
                )
            if rng.start <= global_prev_end:
                errors.append(
                    f"Cross-shard order/overlap violation at shard {shard.shard_index}: "
                    f"start={rng.start} <= global_prev_end={global_prev_end}"
                )
            if min_entry is None:
                min_entry = rng.start
            max_entry = rng.end
            shard_prev_end = rng.end
            global_prev_end = rng.end
            shard_sum += rng.count
            all_assigned_ranges.append(rng)

        if shard_sum != shard.entry_count:
            errors.append(
                f"Shard {shard.shard_index} sum mismatch: range sum {shard_sum} != entry_count {shard.entry_count}"
            )

    if not _ranges_contained_in_merged(all_assigned_ranges, merged_rules):
        errors.append("Assigned shard intervals include entries outside merged rule ranges")

    leaks = _no_whitelist_overlap(all_assigned_ranges, unique_whitelist)
    if leaks:
        errors.append(f"Detected {len(leaks)} whitelisted numbers inside assigned shards (first: {leaks[0]})")

    if summary.total_assigned_entries + summary.overflow_entries != summary.total_requested_entries:
        errors.append(
            f"Conservation error: assigned({summary.total_assigned_entries}) + "
            f"overflow({summary.overflow_entries}) != requested({summary.total_requested_entries})"
        )

    merged_total = sum(r.count for r in merged_rules)
    if summary.total_requested_entries != merged_total - summary.applied_whitelist_count:
        errors.append(
            f"Whitelist subtraction mismatch: requested({summary.total_requested_entries}) != "
            f"merged({merged_total}) - applied_whitelist({summary.applied_whitelist_count})"
        )

    checked_stream_entries = 0
    if verify_full_stream:
        wl_set = set(unique_whitelist)
        stream_prev = -1
        for shard in summary.shards:
            shard_stream_prev = -1
            for rng in shard.ranges:
                for num in range(rng.start, rng.end + 1):
                    if num <= shard_stream_prev or num <= stream_prev:
                        errors.append(f"Full-stream strict ascending failed at {num}")
                        break
                    if num in wl_set:
                        errors.append(f"Full-stream whitelist leak at {num}")
                        break
                    shard_stream_prev = num
                    stream_prev = num
                    checked_stream_entries += 1
                if errors:
                    break
            if errors:
                break

    return InvariantReport(
        passed=len(errors) == 0,
        checked_shards=len(summary.shards),
        checked_ranges=checked_ranges,
        checked_stream_entries=checked_stream_entries,
        min_entry=min_entry,
        max_entry=max_entry,
        errors=errors,
    )


def estimate_callkit_metrics(
    entry_count: int,
    active_shards: int,
) -> dict[str, float | tuple[float, float]]:
    """Estimate rough iPhone 12 Pro Max CallDirectory.db footprint and reload bounds.

    Heuristic assumptions (engineering bounds, not live device measurements):
    - SQLite B-tree + index overhead in iOS CallDirectory.db: ~18 to 26 bytes/entry,
      with ~1.30x transient disk peak during WAL journal commit.
    - iPhone 12 Pro Max (A14 Bionic, NVMe) CallKit extension serial reload with
      10k-entry autoreleasepool batches: ~200k to 600k entries/sec plus ~0.30s to
      0.80s XPC startup/snapshot overhead per active shard.
    """
    mb = 1024.0 * 1024.0
    db_low_mb = (entry_count * 18.0) / mb
    db_high_mb = (entry_count * 26.0) / mb
    wal_peak_high_mb = db_high_mb * 1.30

    if entry_count == 0 or active_shards == 0:
        reload_low_s, reload_high_s = 0.0, 0.0
    else:
        reload_low_s = active_shards * 0.30 + (entry_count / 600_000.0)
        reload_high_s = active_shards * 0.80 + (entry_count / 200_000.0)

    return {
        "db_mb_bounds": (db_low_mb, db_high_mb),
        "wal_peak_high_mb": wal_peak_high_mb,
        "reload_s_bounds": (reload_low_s, reload_high_s),
    }


def _load_repo_default_rules() -> tuple[list[str], int, bool]:
    """Read Config/default_rules.json (read-only) if present to verify consistency."""
    repo_root = Path(__file__).resolve().parent.parent
    config_path = repo_root / "Config" / "default_rules.json"
    if not config_path.is_file():
        return list(DEFAULT_FIVE_PREFIXES), MAX_ENTRIES_PER_SHARD, False

    payload = json.loads(config_path.read_text(encoding="utf-8"))
    enabled_prefixes = [
        rule["rawInput"]
        for rule in payload.get("rules", [])
        if rule.get("isEnabled", True) and "rawInput" in rule
    ]
    cap = int(payload.get("maxEntriesPerShard", MAX_ENTRIES_PER_SHARD))
    return enabled_prefixes, cap, True


def _format_whitelist_variant(e164: int, variant_idx: int) -> str:
    """Format an E.164 integer into realistic Vietnamese string variants for parser stress."""
    national = str(e164)[2:]
    mode = variant_idx % 4
    if mode == 0:
        return "0" + national
    if mode == 1:
        return "+84" + national
    if mode == 2:
        return f"84 {national[:3]} {national[3:]}"
    return f"0{national[:3]}-{national[3:6]}-{national[6:]}"


def _build_stress_inputs(seed: int = 20261217) -> tuple[list[str], list[str]]:
    """Build 50 overlapping/nested prefixes (~9.1M unique entries) + 1,000 whitelist holes."""
    rng = random.Random(seed)

    # 50 prefixes combining mobile (11 E.164 digits) and landline (12 E.164 digits),
    # including broad parents, nested sub-prefixes, adjacent blocks, duplicates, and wildcards.
    prefixes = [
        # Mobile parent blocks (1,000,000 each -> 6,000,000 unique base)
        "0591",
        "0592",
        "0388",
        "0777",
        "0888",
        "0999",
        # Nested & formatted duplicates inside 0591 / 0592 / 0388 / 0777 / 0888 / 0999 (22 items)
        "+84591",
        "84 591 xxxx",
        "05910",
        "05911",
        "05912",
        "05913",
        "05914",
        "05915",
        "05916",
        "05917",
        "05918",
        "05919",
        "059200",
        "059201",
        "059202",
        "03880",
        "03881",
        "03882",
        "07777",
        "08888",
        "09999",
        "84.777.7xxxx",
        # Landline parent & nested blocks (3,100,000 unique base)
        "02489",
        "+842489",
        "84-2489-xxxx",
        "024890",
        "024891",
        "024892",
        "024893",
        "024894",
        "0248910",
        "0248911",
        "0248912",
        "02883",
        "028830",
        "028831",
        "028832",
        "02889",
        "028890",
        "028891",
        "028899",
        "025889",
        "0258890",
        "0258891",
    ]
    assert len(prefixes) == 50, f"Expected 50 stress prefixes, got {len(prefixes)}"

    raw_ranges = [parse_prefix(p).phone_range for p in prefixes]
    merged = merge_intervals([r for r in raw_ranges if r is not None])

    # Include edge-case boundary holes (start, end, adjacent pairs) plus random interior holes.
    holes: set[int] = set()
    for interval in merged[:4]:
        holes.add(interval.start)
        holes.add(interval.end)
        if interval.count >= 10:
            holes.add(interval.start + 5)
            holes.add(interval.start + 6)

    weights = [r.count for r in merged]
    while len(holes) < 1000:
        chosen = rng.choices(merged, weights=weights, k=1)[0]
        holes.add(rng.randint(chosen.start, chosen.end))

    formatted_holes = [
        _format_whitelist_variant(val, idx) for idx, val in enumerate(sorted(holes))
    ]
    return prefixes, formatted_holes


def _format_shard_counts(shards: list[ShardPlan]) -> str:
    return "[" + ", ".join(f"S{s.shard_index}:{s.entry_count:,}" for s in shards) + "]"


def run_benchmark() -> int:
    """Execute all four scenarios, print formatted benchmark reports, and assert invariants."""
    print("=== VNSpamShield CallKit Sharding Benchmark & Invariant Verification ===")

    # ------------------------------------------------------------------
    # Scenario 1: Default 5 prefixes across 9 shards @ 460,000 / shard
    # ------------------------------------------------------------------
    repo_prefixes, repo_cap, loaded_from_repo = _load_repo_default_rules()
    if loaded_from_repo:
        assert repo_prefixes == DEFAULT_FIVE_PREFIXES, (
            f"Config/default_rules.json prefixes {repo_prefixes} != {DEFAULT_FIVE_PREFIXES}"
        )
        assert repo_cap == 460_000, f"Config/default_rules.json maxEntriesPerShard {repo_cap} != 460,000"

    s1_summary, s1_raw, s1_merged, s1_wl = build_partition_plan(
        DEFAULT_FIVE_PREFIXES,
        whitelist_raw=[],
        total_shards=9,
        max_entries_per_shard=460_000,
    )
    s1_invariants = verify_invariants(
        s1_summary,
        merged_rules=s1_merged,
        unique_whitelist=s1_wl,
        per_shard_cap=460_000,
        verify_full_stream=True,
    )

    s1_counts = [s.entry_count for s in s1_summary.shards]
    assert s1_summary.total_requested_entries == 4_100_000
    assert s1_summary.total_assigned_entries == 4_100_000
    assert s1_summary.overflow_entries == 0
    assert s1_counts == [460_000] * 8 + [420_000], f"Unexpected counts: {s1_counts}"
    assert s1_invariants.passed, f"Scenario 1 invariants failed: {s1_invariants.errors}"

    print("\n[Scenario 1] Default 5 Prefixes @ 460,000/shard (9 Channels)")
    print(f"  Config/default_rules.json synced : {loaded_from_repo}")
    print(f"  Prefixes ({len(s1_raw)})                    : {', '.join(DEFAULT_FIVE_PREFIXES)}")
    print(f"  Requested / Assigned / Overflow  : {s1_summary.total_requested_entries:,} / "
          f"{s1_summary.total_assigned_entries:,} / {s1_summary.overflow_entries:,}")
    print(f"  Shards                           : {_format_shard_counts(s1_summary.shards)}")
    print(f"  Latency                          : {s1_summary.timings_ms['total_ms']:.3f} ms")
    print(f"  Invariants                       : PASS (stream checked={s1_invariants.checked_stream_entries:,}, "
          f"min={s1_invariants.min_entry}, max={s1_invariants.max_entry})")

    # ------------------------------------------------------------------
    # Scenario 2: Overflow test adding 059 (10M mobile numbers)
    # ------------------------------------------------------------------
    s2_prefixes = [*DEFAULT_FIVE_PREFIXES, "059"]
    s2_summary, s2_raw, s2_merged, s2_wl = build_partition_plan(
        s2_prefixes,
        whitelist_raw=[],
        total_shards=TOTAL_SHARDS,
        max_entries_per_shard=2_000_000,
    )
    s2_invariants = verify_invariants(
        s2_summary,
        merged_rules=s2_merged,
        unique_whitelist=s2_wl,
        per_shard_cap=2_000_000,
        verify_full_stream=False,
    )

    s2_counts = [s.entry_count for s in s2_summary.shards]
    assert s2_summary.total_requested_entries == 14_100_000
    assert s2_summary.total_assigned_entries == 12_000_000
    assert s2_summary.overflow_entries == 2_100_000
    assert s2_counts == [2_000_000] * 6, f"Unexpected counts: {s2_counts}"
    assert s2_invariants.passed, f"Scenario 2 invariants failed: {s2_invariants.errors}"

    print("\n[Scenario 2] Overflow Test (5 Default Prefixes + 059 [10M mobile])")
    print(f"  Prefixes ({len(s2_raw)})                    : {', '.join(s2_prefixes)}")
    print(f"  Requested / Assigned / Overflow  : {s2_summary.total_requested_entries:,} / "
          f"{s2_summary.total_assigned_entries:,} / {s2_summary.overflow_entries:,}")
    print(f"  Shards                           : {_format_shard_counts(s2_summary.shards)}")
    print(f"  Note                             : 059 (11-digit E.164: 8459xxxxxxxx) sorts before 02x (12-digit)")
    print(f"  Latency                          : {s2_summary.timings_ms['total_ms']:.3f} ms")
    print(f"  Invariants                       : PASS (ranges={s2_invariants.checked_ranges}, "
          f"min={s2_invariants.min_entry}, max={s2_invariants.max_entry})")

    # ------------------------------------------------------------------
    # Scenario 3: Stress test (50 overlapping/nested prefixes + 1,000 holes)
    # ------------------------------------------------------------------
    s3_prefixes, s3_holes = _build_stress_inputs(seed=20261217)
    s3_summary, s3_raw, s3_merged, s3_wl = build_partition_plan(
        s3_prefixes,
        whitelist_raw=s3_holes,
        total_shards=TOTAL_SHARDS,
        max_entries_per_shard=2_000_000,
    )
    t_verify_start = time.perf_counter()
    s3_invariants = verify_invariants(
        s3_summary,
        merged_rules=s3_merged,
        unique_whitelist=s3_wl,
        per_shard_cap=2_000_000,
        verify_full_stream=True,
    )
    verify_ms = (time.perf_counter() - t_verify_start) * 1000.0

    assert len(s3_raw) == 50
    assert len(s3_merged) < len(s3_raw), "Expected overlapping/nested prefixes to merge"
    assert len(s3_wl) == 1000
    assert s3_summary.applied_whitelist_count == 1000
    assert s3_summary.overflow_entries == 0
    assert s3_invariants.passed, f"Scenario 3 invariants failed: {s3_invariants.errors}"
    assert s3_invariants.checked_stream_entries == s3_summary.total_assigned_entries

    print("\n[Scenario 3] Stress Test (50 Overlapping/Nested Prefixes + 1,000 Random Whitelist Holes)")
    print(f"  Raw -> Merged -> Split Ranges    : {len(s3_raw)} -> {len(s3_merged)} -> "
          f"{sum(len(s.ranges) for s in s3_summary.shards)}")
    print(f"  Applied Whitelist Holes          : {s3_summary.applied_whitelist_count:,}")
    print(f"  Requested / Assigned / Overflow  : {s3_summary.total_requested_entries:,} / "
          f"{s3_summary.total_assigned_entries:,} / {s3_summary.overflow_entries:,}")
    print(f"  Shards                           : {_format_shard_counts(s3_summary.shards)}")
    print(
        "  Stage Latencies                  : "
        f"parse={s3_summary.timings_ms['parse_ms']:.3f} ms, "
        f"merge={s3_summary.timings_ms['merge_ms']:.3f} ms, "
        f"whitelist={s3_summary.timings_ms['whitelist_ms']:.3f} ms, "
        f"partition={s3_summary.timings_ms['partition_ms']:.3f} ms, "
        f"total={s3_summary.timings_ms['total_ms']:.3f} ms"
    )
    print(
        f"  Invariants                       : PASS (full sequential stream={s3_invariants.checked_stream_entries:,} "
        f"entries verified in {verify_ms:.1f} ms; curr>prev, 0 overlaps, 0 whitelist leaks)"
    )

    # ------------------------------------------------------------------
    # Scenario 4: Safe Mode Comparison + iPhone 12 Pro Max Estimates
    # ------------------------------------------------------------------
    print("\n[Scenario 4] Safe Mode Comparison & Estimated iPhone 12 Pro Max CallKit Bounds")
    print("  * Estimates use heuristic SQLite B-tree bounds (~18-26 B/entry, 1.3x WAL peak) and")
    print("    A14 NVMe CallDirectory reload throughput (~200k-600k entries/sec + 0.3-0.8s/shard).")

    safe_modes = [250_000, 460_000, 685_000, 1_000_000]
    expected_default_shards = {
        250_000: (9, [250_000] * 9, 1_850_000),
        460_000: (9, [460_000] * 8 + [420_000], 0),
        685_000: (6, [685_000] * 5 + [675_000], 0),
        1_000_000: (9, [1_000_000] * 4 + [100_000, 0, 0, 0, 0], 0),
    }

    for cap in safe_modes:
        shard_total, expected_counts, expected_overflow = expected_default_shards[cap]
        d_sum, _, d_merged, d_wl = build_partition_plan(
            DEFAULT_FIVE_PREFIXES, [], total_shards=shard_total, max_entries_per_shard=cap
        )
        d_inv = verify_invariants(d_sum, d_merged, d_wl, cap)
        assert d_inv.passed, f"Safe Mode default check failed at {cap}: {d_inv.errors}"
        assert [s.entry_count for s in d_sum.shards] == expected_counts
        assert d_sum.overflow_entries == expected_overflow

        f_sum, _, f_merged, f_wl = build_partition_plan(
            s2_prefixes, [], total_shards=shard_total, max_entries_per_shard=cap
        )
        f_inv = verify_invariants(f_sum, f_merged, f_wl, cap)
        assert f_inv.passed, f"Safe Mode full check failed at {cap}: {f_inv.errors}"
        assert f_sum.total_assigned_entries == cap * shard_total
        assert f_sum.overflow_entries == 14_100_000 - (cap * shard_total)

        active_default = sum(1 for s in d_sum.shards if s.entry_count > 0)
        est_shard = estimate_callkit_metrics(cap, 1)
        est_default = estimate_callkit_metrics(d_sum.total_assigned_entries, active_default)
        est_full = estimate_callkit_metrics(f_sum.total_assigned_entries, shard_total)

        s_db = est_shard["db_mb_bounds"]
        s_rel = est_shard["reload_s_bounds"]
        d_db = est_default["db_mb_bounds"]
        d_rel = est_default["reload_s_bounds"]
        f_db = est_full["db_mb_bounds"]
        f_rel = est_full["reload_s_bounds"]

        print(f"\n  Cap = {cap:,}/shard ({shard_total} channels, Total Capacity = {cap * shard_total:,})")
        print(f"    - Per Full Shard     : CallDirectory.db ~{s_db[0]:.1f}-{s_db[1]:.1f} MB "
              f"(WAL peak <= {est_shard['wal_peak_high_mb']:.1f} MB), reload ~{s_rel[0]:.1f}-{s_rel[1]:.1f} s")
        print(f"    - Default 4.1M Rules : {active_default} active shards {_format_shard_counts(d_sum.shards)}")
        print(f"                           DB ~{d_db[0]:.1f}-{d_db[1]:.1f} MB, reload ~{d_rel[0]:.1f}-{d_rel[1]:.1f} s")
        print(f"    - Full Load (14.1M)  : {f_sum.total_assigned_entries:,} assigned, "
              f"{f_sum.overflow_entries:,} overflow")
        print(f"                           DB ~{f_db[0]:.1f}-{f_db[1]:.1f} MB "
              f"(WAL peak <= {est_full['wal_peak_high_mb']:.1f} MB), reload ~{f_rel[0]:.1f}-{f_rel[1]:.1f} s")

    print("\nALL BENCHMARK SCENARIOS AND INVARIANTS PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(run_benchmark())
