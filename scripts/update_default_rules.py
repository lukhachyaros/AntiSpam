#!/usr/bin/env python3
"""CLI tool to update Config/default_rules.json for VNSpamShield.

Normalizes Vietnamese phone prefixes and optional whitelist entries,
auto-assigns readable Vietnamese region/carrier notes, preserves existing
UUIDs/notes for matching rules, bumps revision, and writes RFC3339 UTC
timestamps without fractional seconds to match Swift JSONDecoder.iso8601.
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

FIXED_AREA_REGIONS: dict[str, str] = {
    "0203": "Quảng Ninh",
    "0204": "Bắc Giang",
    "0205": "Lạng Sơn",
    "0206": "Cao Bằng",
    "0207": "Tuyên Quang",
    "0208": "Thái Nguyên",
    "0209": "Bắc Kạn",
    "0210": "Phú Thọ",
    "0211": "Vĩnh Phúc",
    "0212": "Sơn La",
    "0213": "Lai Châu",
    "0214": "Lào Cai",
    "0215": "Điện Biên",
    "0216": "Yên Bái",
    "0218": "Hòa Bình",
    "0219": "Hà Giang",
    "0220": "Hải Dương",
    "0221": "Hưng Yên",
    "0222": "Bắc Ninh",
    "0225": "Hải Phòng",
    "0226": "Hà Nam",
    "0227": "Thái Bình",
    "0228": "Nam Định",
    "0229": "Ninh Bình",
    "0232": "Quảng Bình",
    "0233": "Quảng Trị",
    "0234": "Thừa Thiên Huế",
    "0235": "Quảng Nam",
    "0236": "Đà Nẵng",
    "0237": "Thanh Hóa",
    "0238": "Nghệ An",
    "0239": "Hà Tĩnh",
    "0251": "Đồng Nai",
    "0252": "Bình Thuận",
    "0254": "Bà Rịa - Vũng Tàu",
    "0255": "Quảng Ngãi",
    "0256": "Bình Định",
    "0257": "Phú Yên",
    "0258": "Khánh Hòa",
    "0259": "Ninh Thuận",
    "0260": "Kon Tum",
    "0261": "Đắk Nông",
    "0262": "Đắk Lắk",
    "0263": "Lâm Đồng",
    "0269": "Gia Lai",
    "0270": "Vĩnh Long",
    "0271": "Bình Phước",
    "0272": "Long An",
    "0273": "Tiền Giang",
    "0274": "Bình Dương",
    "0275": "Bến Tre",
    "0276": "Tây Ninh",
    "0277": "Đồng Tháp",
    "0290": "Cà Mau",
    "0291": "Bạc Liêu",
    "0292": "Cần Thơ",
    "0293": "Hậu Giang",
    "0294": "Trà Vinh",
    "0296": "An Giang",
    "0297": "Kiên Giang",
    "0299": "Sóc Trăng",
    "024": "Hà Nội",
    "028": "TP.HCM",
}

MOBILE_CARRIER_PREFIXES: dict[str, str] = {
    "032": "Viettel",
    "033": "Viettel",
    "034": "Viettel",
    "035": "Viettel",
    "036": "Viettel",
    "037": "Viettel",
    "038": "Viettel",
    "039": "Viettel",
    "086": "Viettel",
    "096": "Viettel",
    "097": "Viettel",
    "098": "Viettel",
    "070": "MobiFone",
    "076": "MobiFone",
    "077": "MobiFone",
    "078": "MobiFone",
    "079": "MobiFone",
    "089": "MobiFone",
    "090": "MobiFone",
    "093": "MobiFone",
    "081": "VinaPhone",
    "082": "VinaPhone",
    "083": "VinaPhone",
    "084": "VinaPhone",
    "085": "VinaPhone",
    "088": "VinaPhone",
    "091": "VinaPhone",
    "094": "VinaPhone",
    "052": "Vietnamobile",
    "056": "Vietnamobile",
    "058": "Vietnamobile",
    "092": "Vietnamobile",
    "059": "Gmobile",
    "099": "Gmobile",
    "055": "Wintel / Reddi",
    "087": "ITelecom",
}

MOBILE_PREFIX_STARTS = ("03", "05", "07", "08", "09")
MIN_SHARD_CAP = 100_000
MAX_SHARD_CAP = 2_000_000


def utc_now_rfc3339() -> str:
    """Return current UTC timestamp in YYYY-MM-DDTHH:MM:SSZ (no fractional seconds)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def deterministic_uuid(kind: str, key: str) -> str:
    """Generate a deterministic RFC 4122 uppercase UUID string."""
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"vnspamshield.{kind}.{key}")).upper()


def _strip_formatting(raw: str) -> str:
    return re.sub(r"[\s\-.\(\)\u00a0\u200b\u200e\u200f\u202a\u202c\u202f\ufeff]", "", raw.strip())


def normalize_prefix(raw_token: str) -> str | None:
    """Normalize a prefix string into canonical domestic format (e.g. 02489).

    Returns None if the token is empty, contains non-trailing wildcards,
    has fewer than 3 digits, or exceeds Vietnamese number length bounds.
    """
    cleaned = _strip_formatting(raw_token)
    if not cleaned:
        return None

    # Strip trailing wildcard placeholders (e.g. 02489**** or 02473xxxxxx)
    cleaned = re.sub(r"[xX*#]+$", "", cleaned)
    if not cleaned:
        return None

    # Reject remaining wildcards or unexpected characters
    if re.search(r"[^0-9+]", cleaned):
        return None
    if "+" in cleaned[1:]:
        return None

    if cleaned.startswith("+84"):
        rest = cleaned[3:]
        if rest.startswith("0"):
            rest = rest[1:]
        domestic = "0" + rest
    elif cleaned.startswith("84") and len(cleaned) >= 4:
        rest = cleaned[2:]
        if rest.startswith("0"):
            rest = rest[1:]
        domestic = "0" + rest
    elif cleaned.startswith("0"):
        domestic = cleaned
    elif cleaned.startswith(("1800", "1900")):
        domestic = cleaned
    else:
        return None

    if not domestic.isdigit():
        return None

    length = len(domestic)
    if domestic.startswith(("1800", "1900")):
        return domestic if 4 <= length <= 10 else None
    if length < 3:
        return None
    if domestic.startswith("02"):
        return domestic if length <= 11 else None
    if domestic.startswith(MOBILE_PREFIX_STARTS):
        return domestic if length <= 10 else None
    if domestic.startswith("0"):
        return domestic if length <= 11 else None
    return None


def normalize_single_number(raw_token: str) -> tuple[str, str] | None:
    """Validate and normalize a single whitelist phone number.

    Returns (display_domestic_or_clean, e164_digits) or None if invalid.
    """
    cleaned = _strip_formatting(raw_token)
    if not cleaned or not re.fullmatch(r"\+?\d+", cleaned):
        return None

    if cleaned.startswith("+84"):
        rest = cleaned[3:]
    elif cleaned.startswith("84") and len(cleaned) >= 9:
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
        return rest, "84" + rest

    e164 = "84" + rest
    if not (9 <= len(e164) <= 14):
        return None

    domestic = "0" + rest
    return domestic, e164


def auto_note_for_prefix(prefix: str) -> str:
    """Return a readable Vietnamese description for a normalized domestic prefix."""
    if prefix.startswith("02"):
        for code_len in (4, 3):
            code = prefix[:code_len]
            if code in FIXED_AREA_REGIONS:
                return f"Đầu số spam cố định {FIXED_AREA_REGIONS[code]} ({prefix})"
        return f"Đầu số spam cố định ({prefix})"

    if prefix.startswith(MOBILE_PREFIX_STARTS):
        carrier = MOBILE_CARRIER_PREFIXES.get(prefix[:3])
        if carrier:
            return f"Đầu số spam Di động {carrier} ({prefix})"
        return f"Đầu số spam Di động ({prefix})"

    if prefix.startswith(("1800", "1900")):
        return f"Đầu số tổng đài {prefix[:4]} ({prefix})"

    return f"Đầu số spam ({prefix})"


def split_prefix_tokens(raw_text: str) -> list[str]:
    """Split prefixes on commas, semicolons, or whitespace."""
    return [tok for tok in re.split(r"[,;\s]+", raw_text.strip()) if tok]


def split_whitelist_tokens(raw_text: str) -> list[str]:
    """Split whitelist numbers on commas/semicolons/newlines (or whitespace when unseparated)."""
    stripped = raw_text.strip()
    if not stripped:
        return []
    if re.search(r"[,;\r\n]", stripped):
        return [tok.strip() for tok in re.split(r"[,;\r\n]+", stripped) if tok.strip()]
    return [tok for tok in re.split(r"\s+", stripped) if tok]


def load_or_init_config(config_path: Path, now_iso: str) -> dict[str, Any]:
    """Load existing JSON config if present, otherwise return a fresh schema skeleton."""
    if config_path.exists():
        content = config_path.read_text(encoding="utf-8")
        data = json.loads(content)
        if not isinstance(data, dict):
            raise ValueError(f"Invalid config root object in {config_path}")
        data.setdefault("schemaVersion", 1)
        data.setdefault("revision", 0)
        data.setdefault("updatedAt", now_iso)
        data.setdefault("maxEntriesPerShard", MAX_SHARD_CAP)
        data.setdefault("rules", [])
        data.setdefault("whitelist", [])
        return data

    return {
        "schemaVersion": 1,
        "revision": 0,
        "updatedAt": now_iso,
        "maxEntriesPerShard": MAX_SHARD_CAP,
        "rules": [],
        "whitelist": [],
    }


def update_rules(
    existing_rules: list[dict[str, Any]],
    prefixes_text: str,
    now_iso: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse prefixes and build updated rules preserving metadata for existing rawInputs."""
    existing_by_key: dict[str, dict[str, Any]] = {}
    for rule in existing_rules:
        if not isinstance(rule, dict):
            continue
        raw_val = str(rule.get("rawInput", "")).strip()
        if not raw_val:
            continue
        norm = normalize_prefix(raw_val)
        for key in (raw_val, norm):
            if key and key not in existing_by_key:
                existing_by_key[key] = rule

    tokens = split_prefix_tokens(prefixes_text)
    seen_prefixes: set[str] = set()
    updated: list[dict[str, Any]] = []
    skipped: list[str] = []

    for token in tokens:
        norm = normalize_prefix(token)
        if norm is None:
            skipped.append(token)
            continue
        if norm in seen_prefixes:
            continue
        seen_prefixes.add(norm)

        prev = existing_by_key.get(token.strip()) or existing_by_key.get(norm)
        if prev is not None:
            entry: dict[str, Any] = {
                "id": str(prev.get("id") or deterministic_uuid("rule", norm)),
                "rawInput": str(prev.get("rawInput") or norm),
                "note": str(prev.get("note") or auto_note_for_prefix(norm)),
                "isEnabled": bool(prev.get("isEnabled", True)),
                "createdAt": str(prev.get("createdAt") or now_iso),
            }
            if prev.get("customDomesticLength") is not None:
                entry["customDomesticLength"] = int(prev["customDomesticLength"])
        else:
            entry = {
                "id": deterministic_uuid("rule", norm),
                "rawInput": norm,
                "note": auto_note_for_prefix(norm),
                "isEnabled": True,
                "createdAt": now_iso,
            }
        updated.append(entry)

    return updated, skipped


def update_whitelist(
    existing_whitelist: list[dict[str, Any]],
    whitelist_text: str,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse whitelist numbers and preserve metadata for matching existing numbers."""
    existing_by_e164: dict[str, dict[str, Any]] = {}
    for item in existing_whitelist:
        if not isinstance(item, dict):
            continue
        raw_num = str(item.get("rawNumber", "")).strip()
        if not raw_num:
            continue
        parsed = normalize_single_number(raw_num)
        key = parsed[1] if parsed else raw_num
        if key not in existing_by_e164:
            existing_by_e164[key] = item

    tokens = split_whitelist_tokens(whitelist_text)
    seen_e164: set[str] = set()
    updated: list[dict[str, Any]] = []
    skipped: list[str] = []

    for token in tokens:
        parsed = normalize_single_number(token)
        if parsed is None:
            skipped.append(token)
            continue
        domestic, e164 = parsed
        if e164 in seen_e164:
            continue
        seen_e164.add(e164)

        prev = existing_by_e164.get(e164)
        if prev is not None:
            updated.append(
                {
                    "id": str(prev.get("id") or deterministic_uuid("whitelist", e164)),
                    "rawNumber": str(prev.get("rawNumber") or domestic),
                    "note": str(prev.get("note") or "Số ngoại lệ (Whitelist)"),
                }
            )
        else:
            updated.append(
                {
                    "id": deterministic_uuid("whitelist", e164),
                    "rawNumber": domestic,
                    "note": "Số ngoại lệ (Whitelist)",
                }
            )

    return updated, skipped


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Cập nhật Config/default_rules.json cho VNSpamShield (tương thích Swift ISO8601)."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("Config/default_rules.json"),
        help="Đường dẫn tới file JSON cấu hình (mặc định: Config/default_rules.json)",
    )
    parser.add_argument(
        "--prefixes",
        type=str,
        default=None,
        help="Danh sách đầu số chặn cách nhau bởi dấu phẩy, chấm phẩy hoặc khoảng trắng",
    )
    parser.add_argument(
        "--whitelist",
        type=str,
        default=None,
        help="Danh sách số ngoại lệ (whitelist) tùy chọn, cách nhau bởi dấu phẩy",
    )
    parser.add_argument(
        "--max-per-shard",
        type=int,
        default=None,
        help=f"Giới hạn số tối đa mỗi kênh CallKit ({MIN_SHARD_CAP:,}..{MAX_SHARD_CAP:,})",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    args = parse_args(argv)
    now_iso = utc_now_rfc3339()

    try:
        data = load_or_init_config(args.config, now_iso)
    except Exception as exc:
        print(f"Lỗi đọc file cấu hình {args.config}: {exc}", file=sys.stderr)
        return 1

    if args.max_per_shard is not None:
        if not (MIN_SHARD_CAP <= args.max_per_shard <= MAX_SHARD_CAP):
            print(
                f"Lỗi: --max-per-shard phải nằm trong khoảng {MIN_SHARD_CAP}..{MAX_SHARD_CAP}, "
                f"nhận được {args.max_per_shard}.",
                file=sys.stderr,
            )
            return 1
        data["maxEntriesPerShard"] = args.max_per_shard

    if args.prefixes is not None and args.prefixes.strip():
        updated_rules, skipped_prefixes = update_rules(
            data.get("rules", []),
            args.prefixes,
            now_iso,
        )
        if skipped_prefixes:
            print(
                f"Cảnh báo: Bỏ qua đầu số không hợp lệ (<3 chữ số hoặc sai định dạng): "
                f"{', '.join(skipped_prefixes)}",
                file=sys.stderr,
            )
        if not updated_rules:
            print(
                "Lỗi: Không có đầu số hợp lệ nào trong --prefixes; giữ nguyên cấu hình cũ.",
                file=sys.stderr,
            )
            return 1
        data["rules"] = updated_rules

    if args.whitelist is not None and args.whitelist.strip():
        updated_wl, skipped_wl = update_whitelist(
            data.get("whitelist", []),
            args.whitelist,
        )
        if skipped_wl:
            print(
                f"Cảnh báo: Bỏ qua số ngoại lệ không hợp lệ: {', '.join(skipped_wl)}",
                file=sys.stderr,
            )
        if not updated_wl:
            print(
                "Lỗi: Không có số hợp lệ nào trong --whitelist; giữ nguyên cấu hình cũ.",
                file=sys.stderr,
            )
            return 1
        data["whitelist"] = updated_wl

    data["schemaVersion"] = int(data.get("schemaVersion", 1))
    data["revision"] = int(data.get("revision", 0)) + 1
    data["updatedAt"] = now_iso

    args.config.parent.mkdir(parents=True, exist_ok=True)
    formatted_json = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    args.config.write_text(formatted_json, encoding="utf-8")

    print(
        f"Đã cập nhật {args.config}: revision={data['revision']}, "
        f"updatedAt={data['updatedAt']}, rules={len(data['rules'])}, "
        f"whitelist={len(data['whitelist'])}, maxEntriesPerShard={data['maxEntriesPerShard']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
