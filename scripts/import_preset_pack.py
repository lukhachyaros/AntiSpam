#!/usr/bin/env python3
"""Inspect Vietnamese spam preset packs and merge them into a VNSpamShield rules config.

Pure Python stdlib CLI tool supporting:
- `--list`: display categorized presets, risk levels, and CallKit capacity impact
- `--merge-pack <category_or_ids> --output <path>`: merge presets into a target
  config copy while skipping duplicates, enforcing <= 12,000,000 total capacity,
  bumping `revision`, and writing RFC3339 UTC timestamps (`YYYY-MM-DDTHH:MM:SSZ`).

Safety: `Config/default_rules.json` is NEVER auto-overwritten.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PRESETS_REL = Path("Config/vn_spam_presets.json")
DEFAULT_CONFIG_REL = Path("Config/default_rules.json")
PROTECTED_DEFAULT_RULES = (REPO_ROOT / "Config" / "default_rules.json").resolve()

TOTAL_SHARDS = 9
MIN_SHARD_CAP = 100_000
MAX_SHARD_CAP = 2_000_000
MAX_TOTAL_CAPACITY = TOTAL_SHARDS * MAX_SHARD_CAP  # 18,000,000 (4,140,000 @ 460k default)
MOBILE_PREFIX_STARTS = ("03", "05", "07", "08", "09")


def configure_utf8_stdio() -> None:
    """Ensure UTF-8 console output on Windows so Vietnamese text never raises encoding errors."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def utc_now_rfc3339() -> str:
    """Return current UTC timestamp in YYYY-MM-DDTHH:MM:SSZ without fractional seconds."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def deterministic_rule_uuid(normalized_prefix: str, existing_ids: set[str]) -> str:
    """Generate a deterministic uppercase UUID5, falling back to UUID4 on collision."""
    candidate = str(
        uuid.uuid5(uuid.NAMESPACE_DNS, f"vnspamshield.rule.{normalized_prefix}")
    ).upper()
    if candidate not in existing_ids:
        return candidate
    while True:
        fallback = str(uuid.uuid4()).upper()
        if fallback not in existing_ids:
            return fallback


def _strip_formatting(raw: str) -> str:
    return re.sub(r"[\s\-.()]", "", raw.strip())


def default_domestic_length(normalized_prefix: str) -> int | None:
    """Return default Vietnamese domestic digit length for a normalized prefix."""
    if normalized_prefix.startswith("02"):
        return 11
    if normalized_prefix.startswith(MOBILE_PREFIX_STARTS):
        return 10
    if normalized_prefix.startswith(("1800", "1900")) and 8 <= len(normalized_prefix) <= 11:
        return len(normalized_prefix)
    return None


def parse_prefix_range(
    raw_input: str,
    custom_domestic_length: int | None = None,
) -> tuple[str, int, tuple[int, int]] | None:
    """Parse a rule prefix into (normalized_prefix, domestic_length, (start_e164, end_e164)).

    Mirrors VNPhoneParser.parsePrefix in Shared/PhoneRangeEngine.swift.
    """
    cleaned = _strip_formatting(raw_input)
    if not cleaned:
        return None

    for idx, ch in enumerate(cleaned):
        if ch == "+":
            if idx != 0:
                return None
        elif not ch.isdigit() and ch not in "xX*#":
            return None

    if cleaned.startswith("+"):
        if not cleaned.startswith("+84"):
            return None
        domestic_raw = "0" + cleaned[3:]
    elif cleaned.startswith("84"):
        domestic_raw = "0" + cleaned[2:]
    else:
        domestic_raw = cleaned

    wildcard_match = re.search(r"[xX*#]", domestic_raw)
    if wildcard_match:
        suffix = domestic_raw[wildcard_match.start() :]
        if not re.fullmatch(r"[xX*#]+", suffix):
            return None
        normalized = domestic_raw[: wildcard_match.start()]
    else:
        normalized = domestic_raw

    if not normalized or normalized.startswith("00"):
        return None
    is_hotline = normalized.startswith(("1800", "1900"))
    if not (normalized.startswith("0") or is_hotline):
        return None
    if len(normalized) < 3 or not normalized.isdigit():
        return None

    if custom_domestic_length is not None:
        if not (8 <= custom_domestic_length <= 13):
            return None
        total_digits = custom_domestic_length
    else:
        total_digits = default_domestic_length(normalized)
        if total_digits is None:
            return None

    if len(normalized) > total_digits:
        return None

    remaining = total_digits - len(normalized)
    e164_prefix = ("84" + normalized[1:]) if normalized.startswith("0") else ("84" + normalized)
    start = int(e164_prefix + ("0" * remaining))
    end = int(e164_prefix + ("9" * remaining))
    return normalized, total_digits, (start, end)


def normalize_single_number_e164(raw_number: str) -> int | None:
    """Normalize a single Vietnamese phone number into integer E.164 (84...)."""
    cleaned = _strip_formatting(raw_number)
    if not cleaned:
        return None

    if cleaned.startswith("+84"):
        digits_after_country = cleaned[3:]
    elif cleaned.startswith("84"):
        digits_after_country = cleaned[2:]
    elif cleaned.startswith("0"):
        digits_after_country = cleaned[1:]
    else:
        return None

    if (
        not digits_after_country
        or digits_after_country.startswith("0")
        or not digits_after_country.isdigit()
    ):
        return None

    e164_str = "84" + digits_after_country
    if not (10 <= len(e164_str) <= 12):
        return None
    return int(e164_str)


def compute_effective_entries(
    rules: list[dict[str, Any]],
    whitelist: list[dict[str, Any]],
) -> int:
    """Compute active CallKit entry count after interval merging and whitelist subtraction."""
    raw_ranges: list[tuple[int, int]] = []
    for rule in rules:
        if not isinstance(rule, dict) or not rule.get("isEnabled", True):
            continue
        raw_input = str(rule.get("rawInput", ""))
        custom_len_raw = rule.get("customDomesticLength")
        custom_len = int(custom_len_raw) if custom_len_raw is not None else None
        parsed = parse_prefix_range(raw_input, custom_len)
        if parsed is not None:
            _, _, bounds = parsed
            if bounds[1] >= bounds[0]:
                raw_ranges.append(bounds)

    if not raw_ranges:
        return 0

    raw_ranges.sort()
    merged: list[tuple[int, int]] = []
    for start, end in raw_ranges:
        if merged and start <= merged[-1][1] + 1:
            prev_start, prev_end = merged[-1]
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))

    unique_whitelist = sorted(
        {
            num
            for item in whitelist
            if isinstance(item, dict)
            and (num := normalize_single_number_e164(str(item.get("rawNumber", "")))) is not None
        }
    )

    total = 0
    wl_idx = 0
    wl_len = len(unique_whitelist)
    for start, end in merged:
        while wl_idx < wl_len and unique_whitelist[wl_idx] < start:
            wl_idx += 1
        cursor = start
        while wl_idx < wl_len and unique_whitelist[wl_idx] <= end:
            whitelisted = unique_whitelist[wl_idx]
            if whitelisted > cursor:
                total += whitelisted - cursor
            cursor = whitelisted + 1
            wl_idx += 1
        if cursor <= end:
            total += end - cursor + 1

    return total


def effective_capacity_for_config(config: dict[str, Any]) -> int:
    """Return total CallKit capacity (capped at 12,000,000 across 6 shards)."""
    raw_cap = int(config.get("maxEntriesPerShard", MAX_SHARD_CAP))
    clamped = min(max(raw_cap, MIN_SHARD_CAP), MAX_SHARD_CAP)
    return min(TOTAL_SHARDS * clamped, MAX_TOTAL_CAPACITY)


def resolve_input_path(path_arg: Path, default_rel: Path) -> Path:
    """Resolve default relative paths from REPO_ROOT if invoked outside repository root."""
    if path_arg.exists():
        return path_arg
    if path_arg == default_rel:
        repo_candidate = REPO_ROOT / default_rel
        if repo_candidate.exists():
            return repo_candidate
    return path_arg


def load_presets_catalog(presets_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Load and validate the Vietnamese spam preset catalog JSON."""
    if not presets_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file presets: {presets_path}")

    data = json.loads(presets_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("presets"), list):
        raise ValueError(f"Cấu trúc presets không hợp lệ trong {presets_path}")

    required_fields = (
        "id",
        "prefix",
        "category",
        "region",
        "domesticLength",
        "estimatedCount",
        "riskLevel",
        "description",
    )
    presets: list[dict[str, Any]] = []
    for idx, item in enumerate(data["presets"]):
        if not isinstance(item, dict):
            raise ValueError(f"Preset thứ {idx} không phải JSON object.")
        missing = [field for field in required_fields if field not in item]
        if missing:
            raise ValueError(f"Preset {item.get('id', idx)} thiếu trường bắt buộc: {', '.join(missing)}")
        presets.append(item)

    raw_categories = data.get("categories", [])
    categories = [c for c in raw_categories if isinstance(c, dict) and "id" in c] if isinstance(raw_categories, list) else []
    return categories, presets


def load_rules_config(config_path: Path) -> dict[str, Any]:
    """Load an existing VNSpamShield rules JSON config."""
    if not config_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file cấu hình rules: {config_path}")

    data = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"File cấu hình không hợp lệ (gốc phải là JSON object): {config_path}")
    if not isinstance(data.get("rules", []), list) or not isinstance(data.get("whitelist", []), list):
        raise ValueError(f"File cấu hình thiếu mảng 'rules' hoặc 'whitelist' hợp lệ: {config_path}")

    data.setdefault("schemaVersion", 1)
    data.setdefault("revision", 0)
    data.setdefault("maxEntriesPerShard", MAX_SHARD_CAP)
    data.setdefault("rules", [])
    data.setdefault("whitelist", [])
    return data


def build_existing_rule_index(rules: list[dict[str, Any]]) -> tuple[set[str], set[tuple[str, int]], set[str]]:
    """Index existing rule IDs and normalized (prefix, domestic_length) keys for duplicate skipping."""
    existing_ids: set[str] = set()
    existing_keys: set[tuple[str, int]] = set()
    existing_raw_inputs: set[str] = set()

    for rule in rules:
        if not isinstance(rule, dict):
            continue
        rule_id = str(rule.get("id", "")).strip()
        if rule_id:
            existing_ids.add(rule_id.upper())
        raw_input = str(rule.get("rawInput", "")).strip()
        if not raw_input:
            continue
        existing_raw_inputs.add(raw_input)
        custom_raw = rule.get("customDomesticLength")
        custom_len = int(custom_raw) if custom_raw is not None else None
        parsed = parse_prefix_range(raw_input, custom_len)
        if parsed is not None:
            norm_prefix, dom_len, _ = parsed
            existing_keys.add((norm_prefix, dom_len))

    return existing_ids, existing_keys, existing_raw_inputs


def preset_to_rule(
    preset: dict[str, Any],
    now_iso: str,
    existing_ids: set[str],
) -> tuple[dict[str, Any], str, int]:
    """Convert a preset dict into a VNSpamShield PrefixRule dict."""
    domestic_length = int(preset["domesticLength"])
    parsed = parse_prefix_range(str(preset["prefix"]), domestic_length)
    if parsed is None:
        raise ValueError(f"Preset '{preset['id']}' có đầu số không hợp lệ: {preset['prefix']}")

    norm_prefix, dom_len, _ = parsed
    rule_id = deterministic_rule_uuid(norm_prefix, existing_ids)
    existing_ids.add(rule_id)

    note = str(preset.get("title") or f"Đầu số spam {preset['region']} ({norm_prefix})")
    rule: dict[str, Any] = {
        "id": rule_id,
        "rawInput": norm_prefix,
        "note": note,
        "isEnabled": True,
        "createdAt": now_iso,
    }
    default_len = default_domestic_length(norm_prefix)
    if default_len is None or default_len != dom_len:
        rule["customDomesticLength"] = dom_len
    return rule, norm_prefix, dom_len


def select_presets(
    selector_expr: str,
    presets: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Resolve comma/whitespace/semicolon-separated category IDs, preset IDs, or prefixes."""
    tokens = [tok for tok in re.split(r"[,;\s]+", selector_expr.strip()) if tok]
    if not tokens:
        raise ValueError("Tham số --merge-pack không được để trống.")

    categories_available = {str(p["category"]) for p in presets}
    risk_levels_available = {str(p["riskLevel"]) for p in presets}
    by_id = {str(p["id"]): p for p in presets}
    by_prefix = {str(p["prefix"]): p for p in presets}

    selected_ids: set[str] = set()
    unknown_tokens: list[str] = []

    for tok in tokens:
        if tok == "all":
            selected_ids.update(str(p["id"]) for p in presets)
        elif tok in categories_available:
            selected_ids.update(str(p["id"]) for p in presets if p["category"] == tok)
        elif tok in risk_levels_available:
            selected_ids.update(str(p["id"]) for p in presets if p["riskLevel"] == tok)
        elif tok in by_id:
            selected_ids.add(tok)
        elif tok in by_prefix:
            selected_ids.add(str(by_prefix[tok]["id"]))
        else:
            parsed = parse_prefix_range(tok)
            if parsed is not None and parsed[0] in by_prefix:
                selected_ids.add(str(by_prefix[parsed[0]]["id"]))
            else:
                unknown_tokens.append(tok)

    if unknown_tokens:
        cats = ", ".join(sorted(categories_available))
        ids = ", ".join(str(p["id"]) for p in presets)
        raise ValueError(
            f"Không nhận diện được pack/preset: {', '.join(unknown_tokens)}.\n"
            f"Danh mục hợp lệ: {cats}\n"
            f"Preset ID hợp lệ: {ids}"
        )

    # Preserve deterministic catalog order
    return [p for p in presets if str(p["id"]) in selected_ids]


def format_count(value: int) -> str:
    return f"{value:,}"


def handle_list(
    presets_path: Path,
    config_path: Path,
) -> int:
    """Print categorized presets and their CallKit capacity impact."""
    try:
        categories, presets = load_presets_catalog(presets_path)
    except Exception as exc:
        print(f"Lỗi đọc presets: {exc}", file=sys.stderr)
        return 1

    config: dict[str, Any] | None = None
    config_error: str | None = None
    if config_path.exists():
        try:
            config = load_rules_config(config_path)
        except Exception as exc:
            config_error = str(exc)

    if config is not None:
        base_rules = list(config.get("rules", []))
        base_whitelist = list(config.get("whitelist", []))
        base_entries = compute_effective_entries(base_rules, base_whitelist)
        capacity = effective_capacity_for_config(config)
        _, existing_keys, existing_raw_inputs = build_existing_rule_index(base_rules)
    else:
        base_rules = []
        base_whitelist = []
        base_entries = 0
        capacity = MAX_TOTAL_CAPACITY
        existing_keys = set()
        existing_raw_inputs = set()

    # Preserve declared category ordering, plus any uncategorized entries at end
    ordered_cat_ids: list[str] = [str(c["id"]) for c in categories]
    for p in presets:
        cat_id = str(p["category"])
        if cat_id not in ordered_cat_ids:
            ordered_cat_ids.append(cat_id)
    cat_meta = {str(c["id"]): c for c in categories}

    print(f"Danh mục đầu số spam Việt Nam ({presets_path})")
    if config is not None:
        pct = (base_entries / capacity * 100.0) if capacity else 0.0
        print(
            f"Cấu hình hiện tại ({config_path}): revision={config.get('revision')}, "
            f"rules={len(base_rules)}, active_entries={format_count(base_entries)} / "
            f"{format_count(capacity)} ({pct:.1f}%), còn trống={format_count(max(0, capacity - base_entries))}"
        )
    elif config_error:
        print(f"Cảnh báo: Không đọc được {config_path} ({config_error}); hiển thị dung lượng chuẩn {format_count(MAX_TOTAL_CAPACITY)}.")
    else:
        print(f"Dung lượng mặc định {TOTAL_SHARDS} kênh CallKit: {format_count(TOTAL_SHARDS * 460_000)} số.")
    print("=" * 78)

    for cat_id in ordered_cat_ids:
        cat_presets = [p for p in presets if p["category"] == cat_id]
        if not cat_presets:
            continue
        meta = cat_meta.get(cat_id, {})
        cat_title = meta.get("title", cat_id)
        cat_desc = meta.get("description", "")

        cat_rules_sim = [r for r in base_rules]
        sim_ids, sim_keys, sim_raw = build_existing_rule_index(cat_rules_sim)
        for p in cat_presets:
            rule, norm_p, dom_len = preset_to_rule(p, "1970-01-01T00:00:00Z", sim_ids)
            if (norm_p, dom_len) not in sim_keys and norm_p not in sim_raw:
                sim_keys.add((norm_p, dom_len))
                cat_rules_sim.append(rule)
        projected_cat_total = compute_effective_entries(cat_rules_sim, base_whitelist)
        cat_delta = projected_cat_total - base_entries
        standalone_sum = sum(int(p["estimatedCount"]) for p in cat_presets)
        cat_fits = projected_cat_total <= capacity

        print(f"\n[{cat_id}] {cat_title}")
        if cat_desc:
            print(f"  Mô tả nhóm: {cat_desc}")
        print(
            f"  Tác động nhóm: tổng riêng={format_count(standalone_sum)} | "
            f"ghép vào config thêm +{format_count(cat_delta)} -> "
            f"{format_count(projected_cat_total)} / {format_count(capacity)} "
            f"({'HỢP LỆ' if cat_fits else 'VƯỢT NGƯỠNG!'})"
        )

        for p in cat_presets:
            dom_len = int(p["domesticLength"])
            parsed = parse_prefix_range(str(p["prefix"]), dom_len)
            norm_p = parsed[0] if parsed else str(p["prefix"])
            is_installed = (norm_p, dom_len) in existing_keys or str(p["prefix"]) in existing_raw_inputs

            if is_installed:
                net_delta = 0
            else:
                temp_rule, _, _ = preset_to_rule(p, "1970-01-01T00:00:00Z", set())
                with_one = compute_effective_entries(base_rules + [temp_rule], base_whitelist)
                net_delta = with_one - base_entries

            status_tag = "ĐÃ CÓ" if is_installed else "MỚI"
            baseline_tag = ", baseline" if p.get("isBaseline") else ""
            delta_str = "+0 (đã có/trùng dải)" if net_delta == 0 else f"+{format_count(net_delta)}"

            print(
                f"  - {p['id']:<11} | {p['prefix']:<7} | {p['region']:<10} | "
                f"{dom_len} số | {format_count(int(p['estimatedCount'])):>10} | "
                f"{p['riskLevel']:<14} | [{status_tag}{baseline_tag}] | tác động: {delta_str}"
            )
            print(f"      {p['description']}")

    return 0


def handle_merge_pack(
    presets_path: Path,
    config_path: Path,
    selector_expr: str,
    output_path: Path | None,
) -> int:
    """Merge selected presets into a rules config copy and validate CallKit capacity."""
    if output_path is None:
        print(
            "Lỗi: Bắt buộc truyền --output <path> khi dùng --merge-pack để tránh tự động ghi đè Config/default_rules.json.",
            file=sys.stderr,
        )
        return 1

    if output_path.resolve() == PROTECTED_DEFAULT_RULES:
        print(
            f"Lỗi an toàn: Từ chối ghi đè trực tiếp file gốc được bảo vệ {PROTECTED_DEFAULT_RULES}. "
            "Hãy chọn đường dẫn --output khác.",
            file=sys.stderr,
        )
        return 1

    try:
        _, presets = load_presets_catalog(presets_path)
        selected = select_presets(selector_expr, presets)
        config = load_rules_config(config_path)
    except Exception as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1

    now_iso = utc_now_rfc3339()
    existing_rules = [dict(r) for r in config.get("rules", []) if isinstance(r, dict)]
    whitelist = [dict(w) for w in config.get("whitelist", []) if isinstance(w, dict)]
    existing_ids, existing_keys, existing_raw_inputs = build_existing_rule_index(existing_rules)

    before_entries = compute_effective_entries(existing_rules, whitelist)
    capacity = effective_capacity_for_config(config)

    added_rules: list[dict[str, Any]] = []
    added_prefixes: list[str] = []
    skipped_duplicates: list[str] = []
    broad_warnings: list[dict[str, Any]] = []

    for preset in selected:
        dom_len = int(preset["domesticLength"])
        parsed = parse_prefix_range(str(preset["prefix"]), dom_len)
        if parsed is None:
            print(f"Lỗi: Đầu số preset không hợp lệ: {preset['id']} ({preset['prefix']})", file=sys.stderr)
            return 1
        norm_prefix, normalized_len, _ = parsed

        if (norm_prefix, normalized_len) in existing_keys or norm_prefix in existing_raw_inputs:
            skipped_duplicates.append(norm_prefix)
            continue

        new_rule, norm_p, dom_len = preset_to_rule(preset, now_iso, existing_ids)
        existing_keys.add((norm_p, dom_len))
        existing_raw_inputs.add(norm_p)
        added_rules.append(new_rule)
        added_prefixes.append(norm_p)
        if preset.get("riskLevel") == "broad_warning":
            broad_warnings.append(preset)

    merged_rules = existing_rules + added_rules
    after_entries = compute_effective_entries(merged_rules, whitelist)

    if after_entries > capacity or after_entries > MAX_TOTAL_CAPACITY:
        limit = min(capacity, MAX_TOTAL_CAPACITY)
        print(
            f"Lỗi vượt ngưỡng CallKit: Tổng số sau khi gộp là {format_count(after_entries)} "
            f"(trước: {format_count(before_entries)}, thêm: +{format_count(after_entries - before_entries)}), "
            f"vượt quá giới hạn tối đa {format_count(limit)} số của {TOTAL_SHARDS} kênh.\n"
            "Không ghi file đầu ra. Hãy bỏ bớt đầu số rộng (ví dụ 059) hoặc tách gói nhỏ hơn.",
            file=sys.stderr,
        )
        return 1

    updated_config: dict[str, Any] = {
        "schemaVersion": int(config.get("schemaVersion", 1)),
        "revision": int(config.get("revision", 0)) + 1,
        "updatedAt": now_iso,
        "maxEntriesPerShard": int(config.get("maxEntriesPerShard", MAX_SHARD_CAP)),
        "rules": merged_rules,
        "whitelist": whitelist,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    formatted_json = json.dumps(updated_config, ensure_ascii=False, indent=2) + "\n"
    output_path.write_text(formatted_json, encoding="utf-8")

    for warn_preset in broad_warnings:
        print(
            f"Cảnh báo dải rộng [{warn_preset['id']} / {warn_preset['prefix']}]: "
            f"{warn_preset['description']}",
            file=sys.stderr,
        )

    print(
        f"Đã gộp thành công vào {output_path}: "
        f"revision={updated_config['revision']}, updatedAt={updated_config['updatedAt']}, "
        f"thêm={len(added_rules)} ({', '.join(added_prefixes) if added_prefixes else 'không có'}), "
        f"bỏ qua trùng={len(skipped_duplicates)} ({', '.join(skipped_duplicates) if skipped_duplicates else 'không có'}), "
        f"tổng rules={len(merged_rules)}, "
        f"dung lượng={format_count(after_entries)} / {format_count(min(capacity, MAX_TOTAL_CAPACITY))} "
        f"({(after_entries / min(capacity, MAX_TOTAL_CAPACITY) * 100.0):.1f}%)"
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Công cụ kiểm tra và gộp gói đầu số spam Việt Nam cho VNSpamShield."
    )
    parser.add_argument(
        "--presets",
        type=Path,
        default=DEFAULT_PRESETS_REL,
        help=f"Đường dẫn file JSON danh mục presets (mặc định: {DEFAULT_PRESETS_REL})",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_REL,
        help=f"Đường dẫn file rules JSON đầu vào (mặc định: {DEFAULT_CONFIG_REL})",
    )
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        "--list",
        action="store_true",
        help="Liệt kê các gói đầu số theo nhóm và tác động dung lượng CallKit (tối đa 12.000.000 số).",
    )
    mode_group.add_argument(
        "--merge-pack",
        type=str,
        metavar="<category_or_ids>",
        help="Tên nhóm (vd: voip_hanoi_024) hoặc danh sách preset ID/đầu số cách nhau bởi dấu phẩy (vd: vn-024730,vn-028730).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Đường dẫn file JSON đầu ra khi dùng --merge-pack (bắt buộc; không tự ghi đè Config/default_rules.json).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    configure_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    presets_path = resolve_input_path(args.presets, DEFAULT_PRESETS_REL)
    config_path = resolve_input_path(args.config, DEFAULT_CONFIG_REL)

    if args.list:
        return handle_list(presets_path, config_path)

    return handle_merge_pack(
        presets_path=presets_path,
        config_path=config_path,
        selector_expr=args.merge_pack,
        output_path=args.output,
    )


if __name__ == "__main__":
    raise SystemExit(main())
