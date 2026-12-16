#!/usr/bin/env python3
"""Comprehensive static and mathematical QA verification suite for VNSpamShield.

Validates:
1. YAML files (project.yml, GitHub Actions workflow, GitLab CI).
2. Info.plist manifests for the host app and all 6 CallKit extensions.
3. Asset catalog JSON files and the 1024x1024 PNG app icon.
4. Config/default_rules.json schema, strict RFC3339 UTC timestamps, and
   an independent Python simulation of the Vietnamese prefix parser, interval
   merger, whitelist subtractor, and 6-shard CallKit partitioner.
5. scripts/update_default_rules.py on an isolated temporary copy (zero side-effects).
6. Swift 5.9 / iOS 16.0+ / CallKit static hygiene checks across Shared/,
   CallDirectoryExtension/, App/, and Tests/.
"""

from __future__ import annotations

import json
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import uuid
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

import yaml

ROOT_DIR = Path(__file__).resolve().parent.parent

STRICT_RFC3339_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

EXPECTED_TARGETS = {
    "VNSpamShield",
    "VNSpamShieldExt1",
    "VNSpamShieldExt2",
    "VNSpamShieldExt3",
    "VNSpamShieldExt4",
    "VNSpamShieldExt5",
    "VNSpamShieldExt6",
    "VNSpamShieldExt7",
    "VNSpamShieldExt8",
    "VNSpamShieldExt9",
    "VNSpamShieldTests",
}

EXPECTED_EXTENSION_TARGETS = [f"VNSpamShieldExt{i}" for i in range(1, 10)]
EXPECTED_DEFAULT_PREFIXES = ["02489", "02889", "025889", "02883", "02499"]

EXPECTED_SWIFT_FILES = {
    "Shared/Models.swift",
    "Shared/PhoneRangeEngine.swift",
    "Shared/SnapshotStore.swift",
    "CallDirectoryExtension/CallDirectoryHandler.swift",
    "App/VNSpamShieldApp.swift",
    "App/ContentView.swift",
    "App/RulesView.swift",
    "App/WhitelistAndTestView.swift",
    "App/SettingsView.swift",
    "App/ExtensionDiscovery.swift",
    "App/LocalSyncServer.swift",
    "App/SpamShieldViewModel.swift",
    "Tests/PhoneRangeEngineTests.swift",
}


class VerificationError(AssertionError):
    """Raised when a verification check fails."""


def is_strict_int(value: Any) -> bool:
    """Return True if value is an integer and not a bool."""
    return isinstance(value, int) and not isinstance(value, bool)


def require(condition: bool, message: str) -> None:
    """Assert condition with a clear VerificationError."""
    if not condition:
        raise VerificationError(message)


def contains_token_recursive(obj: Any, needle: str) -> bool:
    """Return True if needle appears in any string key or value inside nested structures."""
    if isinstance(obj, str):
        return needle in obj
    if isinstance(obj, dict):
        return any(
            contains_token_recursive(k, needle) or contains_token_recursive(v, needle)
            for k, v in obj.items()
        )
    if isinstance(obj, (list, tuple, set)):
        return any(contains_token_recursive(item, needle) for item in obj)
    return False


def assert_strict_rfc3339(ts: Any, label: str) -> None:
    """Verify timestamp matches YYYY-MM-DDTHH:MM:SSZ with no fractional seconds."""
    require(isinstance(ts, str), f"{label} must be a string, got {type(ts).__name__}")
    require(
        STRICT_RFC3339_RE.fullmatch(ts) is not None,
        f"{label} must match YYYY-MM-DDTHH:MM:SSZ (no fractional seconds), got {ts!r}",
    )
    try:
        datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError as exc:
        raise VerificationError(f"{label} is not a valid calendar UTC timestamp: {ts!r}") from exc


# ---------------------------------------------------------------------------
# 1. YAML Validation
# ---------------------------------------------------------------------------


def verify_yaml() -> list[str]:
    """Validate project.yml, .github/workflows/build-ipa.yml, and .gitlab-ci.yml."""
    project_yml = ROOT_DIR / "project.yml"
    gh_workflow = ROOT_DIR / ".github" / "workflows" / "build-ipa.yml"
    gitlab_ci = ROOT_DIR / ".gitlab-ci.yml"

    for path in (project_yml, gh_workflow, gitlab_ci):
        require(path.is_file(), f"Missing YAML file: {path.relative_to(ROOT_DIR)}")

    proj = yaml.safe_load(project_yml.read_text(encoding="utf-8"))
    gh = yaml.safe_load(gh_workflow.read_text(encoding="utf-8"))
    gl = yaml.safe_load(gitlab_ci.read_text(encoding="utf-8"))

    require(isinstance(proj, dict), "project.yml root must be a YAML mapping")
    require(isinstance(gh, dict), ".github/workflows/build-ipa.yml root must be a YAML mapping")
    require(isinstance(gl, dict), ".gitlab-ci.yml root must be a YAML mapping")

    require(proj.get("name") == "VNSpamShield", f"project.yml name mismatch: {proj.get('name')!r}")

    base_settings = proj.get("settings", {}).get("base", {})
    require(
        str(base_settings.get("SWIFT_VERSION")) == "5.9",
        f"project.yml SWIFT_VERSION must be '5.9', got {base_settings.get('SWIFT_VERSION')!r}",
    )
    require(
        base_settings.get("CODE_SIGNING_ALLOWED") == "NO",
        f"project.yml base CODE_SIGNING_ALLOWED must be 'NO', got {base_settings.get('CODE_SIGNING_ALLOWED')!r}",
    )

    targets = proj.get("targets")
    require(isinstance(targets, dict), "project.yml targets must be a mapping")
    require(
        set(targets.keys()) == EXPECTED_TARGETS,
        f"project.yml targets mismatch: expected {sorted(EXPECTED_TARGETS)}, got {sorted(targets.keys())}",
    )

    for tname, tdef in targets.items():
        require(isinstance(tdef, dict), f"Target {tname} must be a mapping")
        t_settings = tdef.get("settings", {}).get("base", {})
        require(
            t_settings.get("CODE_SIGNING_ALLOWED") == "NO",
            f"Target {tname} CODE_SIGNING_ALLOWED must be 'NO', got {t_settings.get('CODE_SIGNING_ALLOWED')!r}",
        )

    app_target = targets["VNSpamShield"]
    require(app_target.get("type") == "application", "VNSpamShield must have type 'application'")
    deps = app_target.get("dependencies", [])
    require(isinstance(deps, list) and len(deps) == 9, "VNSpamShield must depend on 9 extensions")
    dep_by_name = {d.get("target"): d for d in deps if isinstance(d, dict)}
    require(
        set(dep_by_name.keys()) == set(EXPECTED_EXTENSION_TARGETS),
        f"VNSpamShield dependencies mismatch: {sorted(dep_by_name.keys())}",
    )
    for ext_name in EXPECTED_EXTENSION_TARGETS:
        dep = dep_by_name[ext_name]
        require(dep.get("embed") is True, f"Dependency {ext_name} must have embed: true")
        require(dep.get("codeSign") is False, f"Dependency {ext_name} must have codeSign: false")

    for i, ext_name in enumerate(EXPECTED_EXTENSION_TARGETS, start=1):
        ext_def = targets[ext_name]
        require(ext_def.get("type") == "app-extension", f"{ext_name} must be app-extension")
        ext_settings = ext_def.get("settings", {}).get("base", {})
        require(
            ext_settings.get("INFOPLIST_FILE") == f"Extensions/Ext{i}/Info.plist",
            f"{ext_name} INFOPLIST_FILE mismatch: {ext_settings.get('INFOPLIST_FILE')!r}",
        )
        app_ext_only = ext_settings.get("APPLICATION_EXTENSION_API_ONLY")
        require(
            app_ext_only in (True, "YES"),
            f"{ext_name} APPLICATION_EXTENSION_API_ONLY must be YES/True, got {app_ext_only!r}",
        )

    tests_target = targets["VNSpamShieldTests"]
    require(tests_target.get("type") == "bundle.unit-test", "VNSpamShieldTests must be bundle.unit-test")

    schemes = proj.get("schemes", {})
    require("VNSpamShield" in schemes, "project.yml must define scheme 'VNSpamShield'")
    scheme = schemes["VNSpamShield"]
    require(
        "VNSpamShield" in scheme.get("build", {}).get("targets", {}),
        "Scheme VNSpamShield build.targets must include VNSpamShield",
    )
    require(
        "VNSpamShieldTests" in scheme.get("test", {}).get("targets", []),
        "Scheme VNSpamShield test.targets must include VNSpamShieldTests",
    )

    require(
        not contains_token_recursive(proj, "application-groups"),
        "project.yml must NOT contain application-groups entitlements",
    )
    require(
        not contains_token_recursive(proj, "CODE_SIGN_ENTITLEMENTS"),
        "project.yml must NOT set CODE_SIGN_ENTITLEMENTS",
    )
    require(
        not list(ROOT_DIR.rglob("*.entitlements")),
        "No .entitlements files should exist for Free Apple ID compatibility",
    )

    # Verify workflow / GitLab CI basic structure
    require("jobs" in gh and "build" in gh["jobs"], "build-ipa.yml must define jobs.build")
    require("stages" in gl and "validate_project" in gl, ".gitlab-ci.yml must define validate_project")

    # Verify all target source and plist paths declared in project.yml exist on disk
    for tname, tdef in targets.items():
        for src in tdef.get("sources", []):
            src_path = src.get("path") if isinstance(src, dict) else src
            if isinstance(src_path, str):
                require(
                    (ROOT_DIR / src_path).exists(),
                    f"Target {tname} source path does not exist: {src_path}",
                )
        plist_rel = tdef.get("settings", {}).get("base", {}).get("INFOPLIST_FILE")
        if isinstance(plist_rel, str):
            require(
                (ROOT_DIR / plist_rel).is_file(),
                f"Target {tname} INFOPLIST_FILE does not exist: {plist_rel}",
            )

    return [
        "Parsed project.yml, .github/workflows/build-ipa.yml, .gitlab-ci.yml with yaml.safe_load",
        "Verified 11 targets, scheme VNSpamShield, SWIFT_VERSION=5.9, CODE_SIGNING_ALLOWED=NO, embed=true/codeSign=false, zero application-groups entitlements",
    ]


# ---------------------------------------------------------------------------
# 2. Plist Validation
# ---------------------------------------------------------------------------


def verify_plists() -> list[str]:
    """Validate App/Info.plist and Extensions/Ext1..6/Info.plist with plistlib."""
    app_plist_path = ROOT_DIR / "App" / "Info.plist"
    require(app_plist_path.is_file(), "Missing App/Info.plist")

    with app_plist_path.open("rb") as fh:
        app_plist = plistlib.load(fh)

    require(isinstance(app_plist, dict), "App/Info.plist root must be dict")
    require(
        is_strict_int(app_plist.get("VNTotalShards")) and app_plist.get("VNTotalShards") == 9,
        f"App/Info.plist VNTotalShards must be int 9, got {app_plist.get('VNTotalShards')!r}",
    )
    require(
        app_plist.get("NSAppTransportSecurity", {}).get("NSAllowsLocalNetworking") is True,
        "App/Info.plist NSAllowsLocalNetworking must be True",
    )
    require(
        isinstance(app_plist.get("UILaunchScreen"), dict),
        "App/Info.plist must contain UILaunchScreen dictionary",
    )
    require(
        not contains_token_recursive(app_plist, "application-groups"),
        "App/Info.plist must not reference application-groups",
    )

    seen_shards: list[int] = []
    for idx in range(1, 10):
        expected_shard = idx - 1
        ext_plist_path = ROOT_DIR / "Extensions" / f"Ext{idx}" / "Info.plist"
        require(ext_plist_path.is_file(), f"Missing {ext_plist_path.relative_to(ROOT_DIR)}")
        with ext_plist_path.open("rb") as fh:
            ext_plist = plistlib.load(fh)

        shard_val = ext_plist.get("VNShardIndex")
        total_val = ext_plist.get("VNTotalShards")
        require(
            is_strict_int(shard_val) and shard_val == expected_shard,
            f"Ext{idx}/Info.plist VNShardIndex must be int {expected_shard}, got {shard_val!r}",
        )
        require(
            is_strict_int(total_val) and total_val == 9,
            f"Ext{idx}/Info.plist VNTotalShards must be int 9, got {total_val!r}",
        )
        seen_shards.append(shard_val)

        ns_ext = ext_plist.get("NSExtension", {})
        require(
            ns_ext.get("NSExtensionPointIdentifier") == "com.apple.callkit.call-directory",
            f"Ext{idx}/Info.plist NSExtensionPointIdentifier mismatch: {ns_ext.get('NSExtensionPointIdentifier')!r}",
        )
        require(
            ns_ext.get("NSExtensionPrincipalClass") == "VNCallDirectoryHandler",
            f"Ext{idx}/Info.plist NSExtensionPrincipalClass mismatch: {ns_ext.get('NSExtensionPrincipalClass')!r}",
        )
        require(
            ext_plist.get("NSAppTransportSecurity", {}).get("NSAllowsLocalNetworking") is True,
            f"Ext{idx}/Info.plist NSAllowsLocalNetworking must be True",
        )
        require(
            not contains_token_recursive(ext_plist, "application-groups"),
            f"Ext{idx}/Info.plist must not reference application-groups",
        )

    require(seen_shards == list(range(9)), f"Shard indices mismatch: {seen_shards}")
    return [
        "Validated App/Info.plist (UILaunchScreen, NSAllowsLocalNetworking=True, VNTotalShards=9)",
        "Validated Extensions/Ext1..Ext9/Info.plist (VNShardIndex=0..8, VNTotalShards=9, VNCallDirectoryHandler, NSAllowsLocalNetworking=True)",
    ]


# ---------------------------------------------------------------------------
# 3. Asset & Icon Validation
# ---------------------------------------------------------------------------


def verify_assets() -> list[str]:
    """Validate PNG magic bytes + 1024x1024 IHDR and all Contents.json files."""
    assets_root = ROOT_DIR / "Resources" / "Assets.xcassets"
    require(assets_root.is_dir(), "Missing Resources/Assets.xcassets directory")

    icon_path = assets_root / "AppIcon.appiconset" / "AppIcon-1024.png"
    require(icon_path.is_file(), "Missing AppIcon-1024.png")

    raw = icon_path.read_bytes()
    require(len(raw) >= 24, f"AppIcon-1024.png too small ({len(raw)} bytes)")
    require(raw[:8] == PNG_MAGIC, "AppIcon-1024.png does not start with valid PNG magic bytes")
    ihdr_len = struct.unpack(">I", raw[8:12])[0]
    ihdr_tag = raw[12:16]
    require(ihdr_len == 13 and ihdr_tag == b"IHDR", f"Invalid PNG IHDR chunk: len={ihdr_len}, tag={ihdr_tag!r}")
    width, height = struct.unpack(">II", raw[16:24])
    require(width == 1024 and height == 1024, f"AppIcon-1024.png dimensions must be 1024x1024, got {width}x{height}")

    contents_files = sorted(assets_root.rglob("Contents.json"))
    require(len(contents_files) >= 3, f"Expected >= 3 Contents.json files, found {len(contents_files)}")
    for cf in contents_files:
        try:
            parsed = json.loads(cf.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise VerificationError(f"Invalid JSON in {cf.relative_to(ROOT_DIR)}: {exc}") from exc
        require(isinstance(parsed, dict), f"{cf.relative_to(ROOT_DIR)} must be a JSON object")

    appicon_json = json.loads((assets_root / "AppIcon.appiconset" / "Contents.json").read_text(encoding="utf-8"))
    filenames = [img.get("filename") for img in appicon_json.get("images", []) if isinstance(img, dict)]
    require("AppIcon-1024.png" in filenames, "AppIcon.appiconset/Contents.json must reference AppIcon-1024.png")

    return [
        f"Verified AppIcon-1024.png ({len(raw):,} bytes, PNG magic OK, IHDR={width}x{height})",
        f"Verified {len(contents_files)} Contents.json files in Resources/Assets.xcassets",
    ]


# ---------------------------------------------------------------------------
# 4. JSON & Independent Math Simulation
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SimRange:
    start: int
    end: int

    @property
    def count(self) -> int:
        return self.end - self.start + 1 if self.end >= self.start else 0


@dataclass(frozen=True)
class SimShard:
    shard_index: int
    ranges: list[SimRange]
    entry_count: int


@dataclass(frozen=True)
class SimSummary:
    shards: list[SimShard]
    total_requested: int
    total_assigned: int
    overflow: int
    applied_whitelist_count: int


def sim_strip_formatting(raw: str) -> str:
    return re.sub(r"[\s\-.\(\)\u00a0\u200b\u200e\u200f\u202a\u202c\u202f\ufeff]", "", raw)


def sim_parse_prefix_range(raw_input: str, custom_domestic_length: int | None = None) -> tuple[str, SimRange]:
    """Independent Python implementation of Vietnamese prefix -> E.164 PhoneRange."""
    cleaned = sim_strip_formatting(raw_input)
    require(bool(cleaned), f"Empty prefix: {raw_input!r}")

    for idx, ch in enumerate(cleaned):
        if ch == "+":
            require(idx == 0, f"Invalid '+' placement in {raw_input!r}")
        else:
            require(ch.isdigit() or ch in "xX*#", f"Invalid character {ch!r} in {raw_input!r}")

    if cleaned.startswith("+"):
        require(cleaned.startswith("+84"), f"Only +84 supported: {raw_input!r}")
        domestic_raw = "0" + cleaned[3:]
    elif cleaned.startswith("84"):
        domestic_raw = "0" + cleaned[2:]
    else:
        domestic_raw = cleaned

    wildcard_match = re.search(r"[xX*#]", domestic_raw)
    if wildcard_match:
        suffix = domestic_raw[wildcard_match.start() :]
        require(all(ch in "xX*#" for ch in suffix), f"Non-trailing wildcard in {raw_input!r}")
        prefix = domestic_raw[: wildcard_match.start()]
    else:
        prefix = domestic_raw

    require(len(prefix) >= 3, f"Prefix too short (<3 digits): {raw_input!r}")
    require(not prefix.startswith("00"), f"Invalid prefix starting with 00: {raw_input!r}")
    is_hotline = prefix.startswith(("1800", "1900"))
    require(prefix.startswith("0") or is_hotline, f"Unsupported prefix start: {raw_input!r}")

    if custom_domestic_length is not None:
        require(8 <= custom_domestic_length <= 13, f"Invalid custom length: {custom_domestic_length}")
        total_digits = custom_domestic_length
    elif prefix.startswith("02"):
        total_digits = 11
    elif prefix[:2] in ("03", "05", "07", "08", "09"):
        total_digits = 10
    elif is_hotline:
        require(8 <= len(prefix) <= 11, f"Hotline requires 8..11 digits or custom length: {raw_input!r}")
        total_digits = len(prefix)
    else:
        raise VerificationError(f"Unknown domestic length class for {raw_input!r}")

    require(len(prefix) <= total_digits, f"Prefix {prefix!r} exceeds total length {total_digits}")
    remaining = total_digits - len(prefix)
    e164_prefix = ("84" + prefix[1:]) if prefix.startswith("0") else ("84" + prefix)
    start = int(e164_prefix + ("0" * remaining))
    end = int(e164_prefix + ("9" * remaining))
    return prefix, SimRange(start=start, end=end)


def sim_normalize_single_number(raw: str) -> int | None:
    """Independent Python normalization of a single VN phone number to E.164 int."""
    cleaned = sim_strip_formatting(raw)
    if not cleaned:
        return None
    if cleaned.startswith("+84"):
        rest = cleaned[3:]
    elif cleaned.startswith("84"):
        rest = cleaned[2:]
    elif cleaned.startswith("0"):
        rest = cleaned[1:]
    elif cleaned.startswith(("1800", "1900")):
        rest = cleaned
    else:
        return None

    if not rest or rest.startswith("0") or not (rest.isascii() and rest.isdigit()):
        return None
    if rest.startswith(("1800", "1900")):
        if not (8 <= len(rest) <= 11):
            return None
        return int("84" + rest)
    e164 = "84" + rest
    if not (9 <= len(e164) <= 14):
        return None
    return int(e164)


def sim_build_plan(
    rules: list[dict[str, Any]],
    whitelist: list[dict[str, Any]],
    total_shards: int = 6,
    max_entries_per_shard: int = 2_000_000,
) -> SimSummary:
    """Independent Python implementation of merge -> whitelist subtraction -> shard partition."""
    shard_count = max(1, total_shards)
    per_shard_cap = min(max(max_entries_per_shard, 100_000), 2_000_000)

    raw_ranges: list[SimRange] = []
    for rule in rules:
        if not rule.get("isEnabled", True):
            continue
        _, rng = sim_parse_prefix_range(
            str(rule["rawInput"]),
            rule.get("customDomesticLength"),
        )
        if rng.count > 0:
            raw_ranges.append(rng)

    raw_ranges.sort(key=lambda r: (r.start, r.end))

    merged: list[SimRange] = []
    for rng in raw_ranges:
        if merged and rng.start <= merged[-1].end + 1:
            merged[-1] = SimRange(start=merged[-1].start, end=max(merged[-1].end, rng.end))
        else:
            merged.append(rng)

    unique_wl = sorted(
        {
            norm
            for entry in whitelist
            if (norm := sim_normalize_single_number(str(entry.get("rawNumber", "")))) is not None
        }
    )

    effective: list[SimRange] = []
    applied_wl = 0
    wl_idx = 0
    for rng in merged:
        while wl_idx < len(unique_wl) and unique_wl[wl_idx] < rng.start:
            wl_idx += 1
        cursor = rng.start
        while wl_idx < len(unique_wl) and unique_wl[wl_idx] <= rng.end:
            w = unique_wl[wl_idx]
            applied_wl += 1
            if w > cursor:
                effective.append(SimRange(start=cursor, end=w - 1))
            cursor = w + 1
            wl_idx += 1
        if cursor <= rng.end:
            effective.append(SimRange(start=cursor, end=rng.end))

    total_requested = sum(r.count for r in effective)
    shard_ranges: list[list[SimRange]] = [[] for _ in range(shard_count)]
    shard_counts = [0] * shard_count
    cur_shard = 0
    total_assigned = 0
    overflow = 0

    for rng in effective:
        cursor = rng.start
        while cursor <= rng.end:
            if cur_shard >= shard_count:
                overflow += rng.end - cursor + 1
                break
            remaining_cap = per_shard_cap - shard_counts[cur_shard]
            if remaining_cap <= 0:
                cur_shard += 1
                continue
            take = min(rng.end - cursor + 1, remaining_cap)
            slice_end = cursor + take - 1
            shard_ranges[cur_shard].append(SimRange(start=cursor, end=slice_end))
            shard_counts[cur_shard] += take
            total_assigned += take
            cursor = slice_end + 1
            if shard_counts[cur_shard] >= per_shard_cap:
                cur_shard += 1

    shards = [
        SimShard(shard_index=i, ranges=shard_ranges[i], entry_count=shard_counts[i])
        for i in range(shard_count)
    ]
    return SimSummary(
        shards=shards,
        total_requested=total_requested,
        total_assigned=total_assigned,
        overflow=overflow,
        applied_whitelist_count=applied_wl,
    )


def assert_strictly_ascending_disjoint(summary: SimSummary) -> None:
    """Verify every shard and inter-shard boundary is strictly ascending with zero overlaps."""
    prev_end = -1
    for shard in summary.shards:
        counted = 0
        for rng in shard.ranges:
            require(rng.start <= rng.end, f"Shard {shard.shard_index} invalid range {rng}")
            require(
                rng.start > prev_end,
                f"Shard {shard.shard_index} non-ascending/overlap: start={rng.start} <= prev_end={prev_end}",
            )
            prev_end = rng.end
            counted += rng.count
        require(
            counted == shard.entry_count,
            f"Shard {shard.shard_index} count mismatch: {counted} != {shard.entry_count}",
        )


def verify_json_and_math() -> list[str]:
    """Validate Config/default_rules.json and run independent math simulation."""
    cfg_path = ROOT_DIR / "Config" / "default_rules.json"
    require(cfg_path.is_file(), "Missing Config/default_rules.json")

    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    require(isinstance(data, dict), "default_rules.json root must be a dict")
    require(
        is_strict_int(data.get("schemaVersion")) and data["schemaVersion"] == 1,
        f"schemaVersion must be 1, got {data.get('schemaVersion')!r}",
    )
    require(
        is_strict_int(data.get("revision")) and data["revision"] >= 1,
        f"revision must be >= 1, got {data.get('revision')!r}",
    )
    assert_strict_rfc3339(data.get("updatedAt"), "default_rules.json updatedAt")
    require(
        is_strict_int(data.get("maxEntriesPerShard")) and data["maxEntriesPerShard"] == 460_000,
        f"maxEntriesPerShard must be 460000, got {data.get('maxEntriesPerShard')!r}",
    )

    rules = data.get("rules")
    require(isinstance(rules, list), "rules must be a list")
    actual_prefixes = [r.get("rawInput") for r in rules]
    require(
        actual_prefixes == EXPECTED_DEFAULT_PREFIXES,
        f"rules mismatch: expected {EXPECTED_DEFAULT_PREFIXES}, got {actual_prefixes}",
    )
    for idx, rule in enumerate(rules):
        uuid.UUID(str(rule.get("id", "")))
        require(rule.get("isEnabled") is True, f"Rule {rule.get('rawInput')} must be enabled")
        assert_strict_rfc3339(rule.get("createdAt"), f"rule[{idx}].createdAt")

    expected_individual = {
        "02489": (842489000000, 842489999999, 1_000_000),
        "02889": (842889000000, 842889999999, 1_000_000),
        "025889": (842588900000, 842588999999, 100_000),
        "02883": (842883000000, 842883999999, 1_000_000),
        "02499": (842499000000, 842499999999, 1_000_000),
    }
    for prefix, (exp_start, exp_end, exp_count) in expected_individual.items():
        norm, rng = sim_parse_prefix_range(prefix)
        require(norm == prefix, f"Normalized prefix mismatch: {norm} != {prefix}")
        require(
            (rng.start, rng.end, rng.count) == (exp_start, exp_end, exp_count),
            f"{prefix} mismatch: got ({rng.start}, {rng.end}, {rng.count})",
        )

    summary = sim_build_plan(
        rules=rules,
        whitelist=data.get("whitelist", []),
        total_shards=9,
        max_entries_per_shard=data["maxEntriesPerShard"],
    )
    assert_strictly_ascending_disjoint(summary)
    require(summary.total_assigned == 4_100_000, f"Expected 4,100,000 total assigned, got {summary.total_assigned}")
    require(summary.overflow == 0, f"Expected 0 overflow, got {summary.overflow}")
    shard_counts = [s.entry_count for s in summary.shards]
    expected_counts = [460_000] * 8 + [420_000]
    require(
        shard_counts == expected_counts,
        f"Unexpected shard distribution: {shard_counts}",
    )

    # Extra self-checks on interval merge, whitelist subtraction, and shard overflow splitting
    merge_wl_summary = sim_build_plan(
        rules=[
            {"rawInput": "02489", "isEnabled": True},
            {"rawInput": "024891", "isEnabled": True},
        ],
        whitelist=[
            {"rawNumber": "02489000000"},
            {"rawNumber": "+842489500000"},
            {"rawNumber": "02489999999"},
        ],
    )
    assert_strictly_ascending_disjoint(merge_wl_summary)
    require(merge_wl_summary.applied_whitelist_count == 3, "Whitelist should subtract 3 boundary/middle entries")
    require(merge_wl_summary.total_assigned == 999_997, f"Expected 999,997 after merge+whitelist, got {merge_wl_summary.total_assigned}")

    overflow_summary = sim_build_plan(
        rules=[
            {"rawInput": "059", "isEnabled": True},
            {"rawInput": "02489", "isEnabled": True},
            {"rawInput": "02889", "isEnabled": True},
            {"rawInput": "02499", "isEnabled": True},
        ],
        whitelist=[],
    )
    assert_strictly_ascending_disjoint(overflow_summary)
    require(overflow_summary.total_assigned == 12_000_000, "Overflow test assigned should cap at 12,000,000")
    require(overflow_summary.overflow == 1_000_000, "Overflow test overflow should be 1,000,000")

    return [
        "Validated Config/default_rules.json (schemaVersion=1, revision>=1, strict RFC3339 UTC, 5 rules)",
        f"Independent math simulation: total_assigned={summary.total_assigned:,}, shard_counts={shard_counts}, overflow={summary.overflow}, strictly ascending & disjoint OK",
    ]


# ---------------------------------------------------------------------------
# 5. update_default_rules.py Temporary-Copy Test
# ---------------------------------------------------------------------------


def verify_update_script_temp_copy() -> list[str]:
    """Run scripts/update_default_rules.py on a temporary copy and ensure zero side-effects."""
    script_path = ROOT_DIR / "scripts" / "update_default_rules.py"
    real_cfg_path = ROOT_DIR / "Config" / "default_rules.json"
    require(script_path.is_file(), "Missing scripts/update_default_rules.py")

    before_bytes = real_cfg_path.read_bytes()
    before_hash = sha256(before_bytes).hexdigest()
    orig_data = json.loads(before_bytes.decode("utf-8"))

    with tempfile.TemporaryDirectory() as tmp_dir:
        temp_cfg = Path(tmp_dir) / "default_rules.json"
        shutil.copy2(real_cfg_path, temp_cfg)

        cmd = [
            sys.executable,
            str(script_path),
            "--config",
            str(temp_cfg),
            "--prefixes",
            "02489, 02889, 059",
            "--whitelist",
            "02489123456",
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        require(
            proc.returncode == 0,
            f"update_default_rules.py exited with {proc.returncode}: stdout={proc.stdout!r}, stderr={proc.stderr!r}",
        )

        updated = json.loads(temp_cfg.read_text(encoding="utf-8"))
        require(updated.get("schemaVersion") == 1, "Updated JSON schemaVersion must be 1")
        require(
            updated.get("revision") == orig_data["revision"] + 1,
            f"Expected revision {orig_data['revision'] + 1}, got {updated.get('revision')!r}",
        )
        assert_strict_rfc3339(updated.get("updatedAt"), "updated default_rules.json updatedAt")

        updated_rules = updated.get("rules", [])
        require(
            [r.get("rawInput") for r in updated_rules] == ["02489", "02889", "059"],
            f"Updated rules mismatch: {updated_rules}",
        )
        orig_by_prefix = {r["rawInput"]: r for r in orig_data["rules"]}
        for rule in updated_rules:
            uuid.UUID(str(rule.get("id", "")))
            assert_strict_rfc3339(rule.get("createdAt"), f"updated rule {rule.get('rawInput')} createdAt")
            if rule["rawInput"] in orig_by_prefix:
                require(
                    rule["id"] == orig_by_prefix[rule["rawInput"]]["id"],
                    f"Existing rule {rule['rawInput']} UUID was not preserved",
                )

        updated_wl = updated.get("whitelist", [])
        require(
            len(updated_wl) == 1 and updated_wl[0].get("rawNumber") == "02489123456",
            f"Updated whitelist mismatch: {updated_wl}",
        )
        uuid.UUID(str(updated_wl[0].get("id", "")))

    after_bytes = real_cfg_path.read_bytes()
    after_hash = sha256(after_bytes).hexdigest()
    require(
        before_bytes == after_bytes and before_hash == after_hash,
        "Real Config/default_rules.json was modified during temporary-copy test!",
    )

    return [
        f"Executed update_default_rules.py on temp copy: revision {orig_data['revision']} -> {updated['revision']}, updatedAt={updated['updatedAt']}, 3 rules + 1 whitelist OK",
        f"Verified zero side-effects on Config/default_rules.json (sha256={after_hash[:16]}...)",
    ]


# ---------------------------------------------------------------------------
# 6. Swift Static Hygiene Checks
# ---------------------------------------------------------------------------


def analyze_swift_source(source: str, rel_path: str) -> str:
    """Lex Swift source respecting comments, normal/multiline/raw strings, and interpolations.

    Checks balanced (), [], {}, unclosed comments/strings, and returns code-only text
    with comments and literal string contents replaced by spaces (preserving newlines).
    """
    n = len(source)
    i = 0
    line = 1
    out: list[str] = []

    # Stack entries: ("paren"|"brace"|"bracket", opener_line) or ("interp", opener_line, hash_count, is_multiline)
    stack: list[tuple[Any, ...]] = []
    pairs = {"(": ")", "[": "]", "{": "}"}
    closing_to_open = {")": "(", "]": "[", "}": "{"}

    def scan_string(start_idx: int, hashes: int, is_multiline: bool, open_line: int) -> int:
        nonlocal line
        idx = start_idx
        delim = '"""' if is_multiline else '"'
        closing_hashes = "#" * hashes
        while idx < n:
            if source.startswith(delim, idx) and source.startswith(closing_hashes, idx + len(delim)):
                end_idx = idx + len(delim) + hashes
                out.append(" " * (end_idx - idx))
                return end_idx
            ch = source[idx]
            if ch == "\n":
                if not is_multiline:
                    raise VerificationError(f"{rel_path}:{open_line}: Unclosed string literal")
                line += 1
                out.append("\n")
                idx += 1
                continue
            if ch == "\\":
                # Check for escape or interpolation \#*(
                after_slash = idx + 1
                if source.startswith(closing_hashes, after_slash) and after_slash + hashes < n:
                    next_pos = after_slash + hashes
                    if source[next_pos] == "(":
                        out.append("  ")
                        stack.append(("interp", line, hashes, is_multiline))
                        return next_pos + 1
                    # Escaped character
                    out.append("  ")
                    idx = next_pos + 1
                    continue
            out.append(" ")
            idx += 1
        raise VerificationError(f"{rel_path}:{open_line}: Unterminated string literal")

    while i < n:
        ch = source[i]

        # Inside string interpolation waiting for closing ')'
        if ch == "\n":
            line += 1
            out.append("\n")
            i += 1
            continue

        # Line comment //
        if source.startswith("//", i):
            while i < n and source[i] != "\n":
                out.append(" ")
                i += 1
            continue

        # Nested block comment /* ... */
        if source.startswith("/*", i):
            comment_line = line
            depth = 1
            out.append("  ")
            i += 2
            while i < n and depth > 0:
                if source.startswith("/*", i):
                    depth += 1
                    out.append("  ")
                    i += 2
                elif source.startswith("*/", i):
                    depth -= 1
                    out.append("  ")
                    i += 2
                elif source[i] == "\n":
                    line += 1
                    out.append("\n")
                    i += 1
                else:
                    out.append(" ")
                    i += 1
            if depth > 0:
                raise VerificationError(f"{rel_path}:{comment_line}: Unterminated block comment")
            continue

        # Raw string literal #"..."# or #"""..."""#
        if ch == "#":
            hash_count = 0
            j = i
            while j < n and source[j] == "#":
                hash_count += 1
                j += 1
            if j < n and source[j] == '"':
                is_multiline = source.startswith('"""', j)
                delim_len = 3 if is_multiline else 1
                out.append(" " * (hash_count + delim_len))
                i = scan_string(j + delim_len, hash_count, is_multiline, line)
                continue

        # Standard or multiline string literal
        if ch == '"':
            is_multiline = source.startswith('"""', i)
            delim_len = 3 if is_multiline else 1
            out.append(" " * delim_len)
            i = scan_string(i + delim_len, 0, is_multiline, line)
            continue

        if ch in pairs:
            stack.append((ch, line))
            out.append(ch)
            i += 1
            continue

        if ch in closing_to_open:
            if not stack:
                raise VerificationError(f"{rel_path}:{line}: Unmatched closing {ch!r}")
            top = stack[-1]
            if top[0] == "interp" and ch == ")":
                _, _, hashes, is_multiline = stack.pop()
                out.append(" ")
                i = scan_string(i + 1, hashes, is_multiline, line)
                continue
            expected_open = closing_to_open[ch]
            if top[0] != expected_open:
                raise VerificationError(
                    f"{rel_path}:{line}: Mismatched {ch!r} closing {top[0]!r} opened at line {top[1]}"
                )
            stack.pop()
            out.append(ch)
            i += 1
            continue

        out.append(ch)
        i += 1

    if stack:
        top = stack[-1]
        raise VerificationError(f"{rel_path}:{top[1]}: Unclosed {top[0]!r} at end of file")

    return "".join(out)


def find_two_arg_onchange(code_only: str) -> list[int]:
    """Return 1-based line numbers of any `.onChange(of: ...) { a, b in` occurrences."""
    bad_lines: list[int] = []
    for match in re.finditer(r"\.onChange\s*\(", code_only):
        # Advance past balanced (...) argument list
        pos = match.end() - 1
        depth = 0
        while pos < len(code_only):
            c = code_only[pos]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth == 0:
                    pos += 1
                    break
            pos += 1
        while pos < len(code_only) and code_only[pos].isspace():
            pos += 1
        if pos < len(code_only) and code_only[pos] == "{":
            # Scan closure header before 'in' (at brace depth 1)
            brace_depth = 1
            k = pos + 1
            header_chars: list[str] = []
            while k < len(code_only) and brace_depth > 0:
                c = code_only[k]
                if c == "{":
                    brace_depth += 1
                elif c == "}":
                    brace_depth -= 1
                elif brace_depth == 1:
                    header_chars.append(c)
                k += 1
            header = "".join(header_chars).lstrip()
            if header.startswith("["):
                close_bracket = header.find("]")
                if close_bracket != -1:
                    header = header[close_bracket + 1 :]
            if re.match(
                r"^\s*(?:\([^)]*,[^)]*\)|[A-Za-z_][A-Za-z0-9_]*(?:\s*,\s*[A-Za-z_][A-Za-z0-9_]*)+)\s+in\b",
                header,
                re.DOTALL,
            ):
                line_no = code_only[: match.start()].count("\n") + 1
                bad_lines.append(line_no)
    return bad_lines


def verify_swift_hygiene() -> list[str]:
    """Run static hygiene checks across Shared/, CallDirectoryExtension/, App/, and Tests/."""
    swift_dirs = ["Shared", "CallDirectoryExtension", "App", "Tests"]
    discovered_rel: set[str] = set()

    for rel_dir in swift_dirs:
        dir_path = ROOT_DIR / rel_dir
        require(dir_path.is_dir(), f"Missing Swift directory: {rel_dir}/")
        files = sorted(dir_path.rglob("*.swift"))
        require(bool(files), f"No .swift files found under {rel_dir}/")
        for f in files:
            discovered_rel.add(f.relative_to(ROOT_DIR).as_posix())

    missing_expected = sorted(EXPECTED_SWIFT_FILES - discovered_rel)
    require(not missing_expected, f"Missing expected Swift files: {missing_expected}")

    stripped_by_file: dict[str, str] = {}
    for rel in sorted(discovered_rel):
        content = (ROOT_DIR / rel).read_text(encoding="utf-8")
        require(bool(content.strip()), f"Empty Swift file: {rel}")
        code_only = analyze_swift_source(content, rel)
        stripped_by_file[rel] = code_only

        # Disallow UIKit / SwiftUI in Shared/ and CallDirectoryExtension/
        if rel.startswith(("Shared/", "CallDirectoryExtension/")):
            bad_imports = re.findall(r"^\s*import\s+(SwiftUI|UIKit)\b", code_only, re.MULTILINE)
            require(
                not bad_imports,
                f"{rel} must not import {bad_imports} (extension-safe pure Swift required)",
            )

        # Disallow iOS 17-only APIs anywhere
        require(
            re.search(r"@Observable\b", code_only) is None,
            f"{rel} uses iOS 17-only @Observable",
        )
        require(
            re.search(r"\bContentUnavailableView\b", code_only) is None,
            f"{rel} uses iOS 17-only ContentUnavailableView",
        )
        two_arg_lines = find_two_arg_onchange(code_only)
        require(
            not two_arg_lines,
            f"{rel} uses iOS 17-only 2-parameter .onChange at line(s) {two_arg_lines}",
        )

    # Extension handler checks
    handler_rel = "CallDirectoryExtension/CallDirectoryHandler.swift"
    handler_raw = (ROOT_DIR / handler_rel).read_text(encoding="utf-8")
    handler_code = stripped_by_file[handler_rel]
    for required_token in (
        "@objc(VNCallDirectoryHandler)",
        "autoreleasepool",
        "removeAllBlockingEntries",
        "SO_NOSIGPIPE",
    ):
        require(
            required_token in handler_code,
            f"{handler_rel} missing required CallKit pattern: {required_token}",
        )
    require(
        "DispatchSemaphore" not in handler_raw and "DispatchSemaphore" not in handler_code,
        f"{handler_rel} must NOT use DispatchSemaphore",
    )
    require(
        "URLSession" not in handler_raw and "URLSession" not in handler_code,
        f"{handler_rel} must NOT use URLSession (keep CFNetwork out of extension)",
    )

    # Host App CallKit dynamic discovery check (never hardcode com.vnspamshield.app.ext*)
    for rel, code_only in stripped_by_file.items():
        if rel.startswith("App/"):
            raw = (ROOT_DIR / rel).read_text(encoding="utf-8")
            require(
                "com.vnspamshield.app.ext" not in raw,
                f"{rel} must not hardcode 'com.vnspamshield.app.ext*'; use ExtensionDiscovery",
            )
            for call_name in ("reloadExtension", "getEnabledStatusForExtension"):
                for m in re.finditer(rf"\b{call_name}\s*\([^)]*\)", code_only):
                    require(
                        "com.vnspamshield.app.ext" not in m.group(0),
                        f"{rel} hardcodes extension ID in {call_name}: {m.group(0)}",
                    )

    return [
        f"Verified {len(discovered_rel)} Swift files exist with balanced braces/parens/brackets and clean string/comment lexing",
        "Verified Shared/ and CallDirectoryExtension/ have zero SwiftUI/UIKit imports",
        "Verified CallDirectoryHandler.swift has @objc(VNCallDirectoryHandler), autoreleasepool, removeAllBlockingEntries, SO_NOSIGPIPE, zero URLSession, and zero DispatchSemaphore",
        "Verified App/ uses dynamic ExtensionDiscovery without hardcoded com.vnspamshield.app.ext* and uses zero iOS 17-only @Observable/ContentUnavailableView/2-arg .onChange",
        "Verified Tests/PhoneRangeEngineTests.swift exists and passes all static hygiene checks",
    ]


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    sections = [
        ("1. YAML Validation", verify_yaml),
        ("2. Plist Validation", verify_plists),
        ("3. Asset & Icon Validation", verify_assets),
        ("4. JSON & Independent Math Simulation", verify_json_and_math),
        ("5. update_default_rules.py Temp-Copy Test", verify_update_script_temp_copy),
        ("6. Swift Static Hygiene Checks", verify_swift_hygiene),
    ]

    print(f"=== VNSpamShield QA Verification ({ROOT_DIR}) ===")
    failures = 0
    for title, fn in sections:
        try:
            details = fn()
            print(f"[PASS] {title}")
            for line in details:
                print(f"       - {line}")
        except Exception as exc:
            failures += 1
            print(f"[FAIL] {title}: {exc}", file=sys.stderr)

    print("============================================================")
    if failures == 0:
        print("ALL QA CHECKS PASSED (6/6 sections, exit code 0)")
        return 0

    print(f"QA VERIFICATION FAILED ({failures}/{len(sections)} sections failed)", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
