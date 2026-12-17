#!/usr/bin/env python3
"""Opt-in CLI to convert VNSpamShield from Free Apple ID mode to Paid Apple Developer mode.

Generates App and Extension `.entitlements` files (`com.apple.security.application-groups`),
updates `App/Info.plist` and `Extensions/Ext1..N/Info.plist` (`VNAppGroupID`,
`VNTotalShards`, `VNShardIndex`), and writes a Paid-Dev `project.yml` configured for
Xcode Automatic Signing and N CallKit Call Directory Extensions (6..25 shards).

Implemented using Python standard library modules only so it runs on any Windows,
macOS, or Linux environment without third-party dependencies.
"""

from __future__ import annotations

import argparse
import json
import plistlib
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MIN_SHARDS = 6
MAX_SHARDS = 25
DEFAULT_SHARDS = 15
DEFAULT_APP_GROUP = "group.com.vnspamshield.shared"
DEFAULT_BUNDLE_ID = "com.vnspamshield.app"
MAX_ENTRIES_PER_SHARD = 2_000_000

TEAM_ID_RE = re.compile(r"^[A-Za-z0-9]{1,32}$")
APP_GROUP_RE = re.compile(r"^group\.[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")
BUNDLE_ID_RE = re.compile(r"^[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")


def yaml_quote(value: str) -> str:
    """Return a YAML-safe double-quoted scalar using JSON escaping."""
    return json.dumps(value, ensure_ascii=False)


def write_utf8_lf(path: Path, text: str) -> None:
    """Write UTF-8 text using LF line endings regardless of host OS."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if not normalized.endswith("\n"):
        normalized += "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(normalized.encode("utf-8"))


def write_plist_xml(path: Path, payload: dict[str, Any]) -> None:
    """Serialize a dictionary as UTF-8 Apple XML Property List with LF endings."""
    raw_bytes = plistlib.dumps(payload, fmt=plistlib.FMT_XML, sort_keys=True)
    text = raw_bytes.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    if not text.endswith("\n"):
        text += "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def read_plist_dict(path: Path) -> dict[str, Any]:
    """Read an Apple plist file and ensure the root object is a dictionary."""
    data = plistlib.loads(path.read_bytes())
    if not isinstance(data, dict):
        raise ValueError(f"Root của plist không phải dictionary: {path}")
    return data


def clone_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Deep-copy a plist-compatible dictionary via plistlib round-trip."""
    return plistlib.loads(plistlib.dumps(data, fmt=plistlib.FMT_XML))


def default_extension_info_template() -> dict[str, Any]:
    """Return a fallback CallKit Call Directory Extension Info.plist dictionary."""
    return {
        "CFBundleDevelopmentRegion": "vi",
        "CFBundleDisplayName": "VNSpamShield - Kênh 1",
        "CFBundleExecutable": "$(EXECUTABLE_NAME)",
        "CFBundleIdentifier": "$(PRODUCT_BUNDLE_IDENTIFIER)",
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": "$(PRODUCT_NAME)",
        "CFBundlePackageType": "$(PRODUCT_BUNDLE_PACKAGE_TYPE)",
        "CFBundleShortVersionString": "$(MARKETING_VERSION)",
        "CFBundleVersion": "$(CURRENT_PROJECT_VERSION)",
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        "NSExtension": {
            "NSExtensionPointIdentifier": "com.apple.callkit.call-directory",
            "NSExtensionPrincipalClass": "VNCallDirectoryHandler",
        },
        "VNShardIndex": 0,
        "VNTotalShards": DEFAULT_SHARDS,
    }


def extract_project_metadata(project_yml_path: Path) -> dict[str, str]:
    """Extract version and platform defaults from an existing project.yml if present."""
    defaults = {
        "ios_target": "16.0",
        "swift_version": "5.9",
        "device_family": "1",
        "marketing_version": "1.0.0",
        "build_version": "1",
    }
    if not project_yml_path.is_file():
        return defaults

    content = project_yml_path.read_text(encoding="utf-8")
    patterns = {
        "ios_target": r'^\s*IPHONEOS_DEPLOYMENT_TARGET:\s*["\']?([^"\'\r\n#]+)["\']?',
        "swift_version": r'^\s*SWIFT_VERSION:\s*["\']?([^"\'\r\n#]+)["\']?',
        "device_family": r'^\s*TARGETED_DEVICE_FAMILY:\s*["\']?([^"\'\r\n#]+)["\']?',
        "marketing_version": r'^\s*MARKETING_VERSION:\s*["\']?([^"\'\r\n#]+)["\']?',
        "build_version": r'^\s*CURRENT_PROJECT_VERSION:\s*["\']?([^"\'\r\n#]+)["\']?',
    }
    for key, pattern in patterns.items():
        match = re.search(pattern, content, flags=re.MULTILINE)
        if match:
            value = match.group(1).strip()
            if value:
                defaults[key] = value
    return defaults


def derive_bundle_ids(main_bundle_id: str) -> tuple[str, str, str]:
    """Derive (bundle_id_prefix, main_bundle_id, tests_bundle_id) cleanly."""
    if main_bundle_id.endswith(".app") and main_bundle_id.count(".") >= 2:
        prefix = main_bundle_id[:-4]
        tests_id = f"{prefix}.tests"
    elif "." in main_bundle_id:
        prefix = main_bundle_id.rsplit(".", 1)[0]
        tests_id = f"{main_bundle_id}.tests"
    else:
        prefix = main_bundle_id
        tests_id = f"{main_bundle_id}.tests"
    return prefix, main_bundle_id, tests_id


def build_entitlements_dict(existing_path: Path, app_group: str) -> dict[str, Any]:
    """Create or update an entitlements dictionary with the requested App Group ID."""
    payload: dict[str, Any] = {}
    if existing_path.is_file():
        try:
            loaded = read_plist_dict(existing_path)
            payload.update(loaded)
        except Exception:
            payload = {}
    payload["com.apple.security.application-groups"] = [app_group]
    return payload


def render_paid_dev_project_yml(
    team_id: str,
    app_group: str,
    shards: int,
    main_bundle_id: str,
    metadata: dict[str, str],
    include_privacy: bool = False,
) -> str:
    """Render a valid XcodeGen `project.yml` for Paid Apple Developer mode."""
    bundle_prefix, app_bundle_id, tests_bundle_id = derive_bundle_ids(main_bundle_id)
    max_numbers_millions = (shards * MAX_ENTRIES_PER_SHARD) // 1_000_000

    privacy_lines = (
        [
            "      - path: Resources/PrivacyInfo.xcprivacy",
            "        buildPhase: resources",
        ]
        if include_privacy
        else []
    )

    lines: list[str] = [
        "# Generated by scripts/enable_paid_dev_mode.py (Paid Apple Developer Mode)",
        f"# Shards: {shards} (up to {max_numbers_millions}M numbers) | App Group: {app_group}",
        "",
        "name: VNSpamShield",
        "",
        "options:",
        f"  bundleIdPrefix: {yaml_quote(bundle_prefix)}",
        "  deploymentTarget:",
        f"    iOS: {yaml_quote(metadata['ios_target'])}",
        "  createIntermediateGroups: true",
        "",
        "settings:",
        "  base:",
        f"    SWIFT_VERSION: {yaml_quote(metadata['swift_version'])}",
        f"    IPHONEOS_DEPLOYMENT_TARGET: {yaml_quote(metadata['ios_target'])}",
        f"    TARGETED_DEVICE_FAMILY: {yaml_quote(metadata['device_family'])}",
        f"    MARKETING_VERSION: {yaml_quote(metadata['marketing_version'])}",
        f"    CURRENT_PROJECT_VERSION: {yaml_quote(metadata['build_version'])}",
        f"    DEVELOPMENT_TEAM: {yaml_quote(team_id)}",
        "    CODE_SIGN_STYLE: Automatic",
        "",
        "targets:",
        "  VNSpamShield:",
        "    type: application",
        "    platform: iOS",
        "    sources:",
        "      - path: App",
        "        excludes:",
        "          - Info.plist",
        '          - "*.entitlements"',
        "      - path: Shared",
        "      - path: Config/default_rules.json",
        "        buildPhase: resources",
        *privacy_lines,
        "      - path: Resources/Assets.xcassets",
        "        buildPhase: resources",
        "    settings:",
        "      base:",
        f"        PRODUCT_BUNDLE_IDENTIFIER: {yaml_quote(app_bundle_id)}",
        "        INFOPLIST_FILE: App/Info.plist",
        "        GENERATE_INFOPLIST_FILE: NO",
        "        CODE_SIGN_ENTITLEMENTS: App/VNSpamShield.entitlements",
        "        ASSETCATALOG_COMPILER_APPICON_NAME: AppIcon",
        "        ASSETCATALOG_COMPILER_GLOBAL_ACCENT_COLOR_NAME: AccentColor",
        f"        DEVELOPMENT_TEAM: {yaml_quote(team_id)}",
        "        CODE_SIGN_STYLE: Automatic",
        "    dependencies:",
    ]

    for idx in range(1, shards + 1):
        lines.extend(
            [
                f"      - target: VNSpamShieldExt{idx}",
                "        embed: true",
                "        codeSign: true",
            ]
        )

    for idx in range(1, shards + 1):
        ext_target = f"VNSpamShieldExt{idx}"
        ext_bundle_id = f"{app_bundle_id}.ext{idx}"
        ext_plist = f"Extensions/Ext{idx}/Info.plist"
        ext_entitlements = f"Extensions/Ext{idx}/{ext_target}.entitlements"
        lines.extend(
            [
                "",
                f"  {ext_target}:",
                "    type: app-extension",
                "    platform: iOS",
                "    sources:",
                "      - path: CallDirectoryExtension",
                "      - path: Shared",
                "      - path: Config/default_rules.json",
                "        buildPhase: resources",
                *privacy_lines,
                "    settings:",
                "      base:",
                f"        PRODUCT_BUNDLE_IDENTIFIER: {yaml_quote(ext_bundle_id)}",
                f"        INFOPLIST_FILE: {ext_plist}",
                "        GENERATE_INFOPLIST_FILE: NO",
                f"        CODE_SIGN_ENTITLEMENTS: {ext_entitlements}",
                "        APPLICATION_EXTENSION_API_ONLY: YES",
                "        SKIP_INSTALL: YES",
                f"        DEVELOPMENT_TEAM: {yaml_quote(team_id)}",
                "        CODE_SIGN_STYLE: Automatic",
            ]
        )

    lines.extend(
        [
            "",
            "  VNSpamShieldTests:",
            "    type: bundle.unit-test",
            "    platform: iOS",
            "    sources:",
            "      - path: Shared",
            "      - path: Tests",
            "      - path: Config/default_rules.json",
            "        buildPhase: resources",
            "    settings:",
            "      base:",
            f"        PRODUCT_BUNDLE_IDENTIFIER: {yaml_quote(tests_bundle_id)}",
            "        GENERATE_INFOPLIST_FILE: YES",
            '        TEST_HOST: ""',
            '        BUNDLE_LOADER: ""',
            f"        DEVELOPMENT_TEAM: {yaml_quote(team_id)}",
            "        CODE_SIGN_STYLE: Automatic",
            "",
            "schemes:",
            "  VNSpamShield:",
            "    build:",
            "      targets:",
            "        VNSpamShield: all",
            "        VNSpamShieldTests: [test]",
            "    test:",
            "      targets:",
            "        - VNSpamShieldTests",
        ]
    )

    return "\n".join(lines) + "\n"


def backup_existing_files(project_root: Path) -> Path:
    """Create a timestamped backup of files modified by Paid Dev mode."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_root = project_root / "Config" / "PaidDev" / f"backup-{stamp}"
    backup_root.mkdir(parents=True, exist_ok=True)

    for rel_path in (Path("project.yml"), Path("App/Info.plist")):
        src = project_root / rel_path
        if src.is_file():
            dst = backup_root / rel_path
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    ext_dir = project_root / "Extensions"
    if ext_dir.is_dir():
        shutil.copytree(ext_dir, backup_root / "Extensions", dirs_exist_ok=True)

    return backup_root


def validate_inputs(args: argparse.Namespace) -> tuple[Path, str, str, int, str]:
    """Validate CLI inputs and return normalized values."""
    project_root = args.project_root.resolve()
    if not project_root.is_dir():
        raise ValueError(f"--project-root không phải thư mục hợp lệ: {project_root}")

    app_plist = project_root / "App" / "Info.plist"
    project_yml = project_root / "project.yml"
    if not app_plist.is_file() or not project_yml.is_file():
        raise ValueError(
            f"Thư mục {project_root} không có đầy đủ App/Info.plist và project.yml của VNSpamShield."
        )

    team_id = args.team_id.strip().upper()
    if not TEAM_ID_RE.fullmatch(team_id):
        raise ValueError(
            f"--team-id không hợp lệ ('{args.team_id}'). Chỉ chấp nhận chữ cái ASCII và chữ số (vd: AB12CD34EF)."
        )
    if len(team_id) != 10:
        print(
            f"Cảnh báo: Apple Team ID thông thường dài đúng 10 ký tự (nhận '{team_id}', độ dài {len(team_id)}).",
            file=sys.stderr,
        )

    app_group = args.app_group.strip()
    if not APP_GROUP_RE.fullmatch(app_group):
        raise ValueError(
            f"--app-group không hợp lệ ('{app_group}'). Phải bắt đầu bằng 'group.' theo chuẩn reverse-DNS (vd: {DEFAULT_APP_GROUP})."
        )

    shards = int(args.shards)
    if not (MIN_SHARDS <= shards <= MAX_SHARDS):
        raise ValueError(
            f"--shards phải nằm trong khoảng {MIN_SHARDS}..{MAX_SHARDS} (nhận {shards})."
        )

    bundle_id = args.bundle_id.strip()
    if not BUNDLE_ID_RE.fullmatch(bundle_id):
        raise ValueError(
            f"--bundle-id không hợp lệ ('{bundle_id}'). Phải theo chuẩn reverse-DNS (vd: {DEFAULT_BUNDLE_ID})."
        )

    return project_root, team_id, app_group, shards, bundle_id


def apply_paid_dev_mode(
    project_root: Path,
    team_id: str,
    app_group: str,
    shards: int,
    bundle_id: str,
    *,
    dry_run: bool = False,
    create_backup: bool = False,
) -> dict[str, Any]:
    """Generate/update entitlements, Info.plists, and project.yml inside project_root."""
    app_plist_path = project_root / "App" / "Info.plist"
    app_entitlements_path = project_root / "App" / "VNSpamShield.entitlements"
    project_yml_path = project_root / "project.yml"

    app_plist = read_plist_dict(app_plist_path)
    app_plist["VNAppGroupID"] = app_group
    app_plist["VNTotalShards"] = shards
    app_plist["ITSAppUsesNonExemptEncryption"] = False
    app_plist["CFBundleIconName"] = "AppIcon"

    ext1_plist_path = project_root / "Extensions" / "Ext1" / "Info.plist"
    if ext1_plist_path.is_file():
        ext_template = read_plist_dict(ext1_plist_path)
    else:
        ext_template = default_extension_info_template()

    app_entitlements = build_entitlements_dict(app_entitlements_path, app_group)

    ext_updates: list[tuple[Path, dict[str, Any], Path, dict[str, Any]]] = []
    for idx in range(1, shards + 1):
        ext_dir = project_root / "Extensions" / f"Ext{idx}"
        plist_path = ext_dir / "Info.plist"
        entitlements_path = ext_dir / f"VNSpamShieldExt{idx}.entitlements"

        if plist_path.is_file():
            ext_plist = read_plist_dict(plist_path)
        else:
            ext_plist = clone_dict(ext_template)

        ext_plist["CFBundleDisplayName"] = f"VNSpamShield - Kênh {idx}"
        ext_plist["VNAppGroupID"] = app_group
        ext_plist["VNShardIndex"] = idx - 1
        ext_plist["VNTotalShards"] = shards

        ext_entitlements = build_entitlements_dict(entitlements_path, app_group)
        ext_updates.append((plist_path, ext_plist, entitlements_path, ext_entitlements))

    metadata = extract_project_metadata(project_yml_path)
    has_privacy = (project_root / "Resources" / "PrivacyInfo.xcprivacy").is_file()
    rendered_yml = render_paid_dev_project_yml(
        team_id=team_id,
        app_group=app_group,
        shards=shards,
        main_bundle_id=bundle_id,
        metadata=metadata,
        include_privacy=has_privacy,
    )

    backup_path: Path | None = None
    if not dry_run:
        if create_backup:
            backup_path = backup_existing_files(project_root)

        write_plist_xml(app_entitlements_path, app_entitlements)
        write_plist_xml(app_plist_path, app_plist)
        for plist_path, ext_plist, entitlements_path, ext_entitlements in ext_updates:
            write_plist_xml(plist_path, ext_plist)
            write_plist_xml(entitlements_path, ext_entitlements)
        write_utf8_lf(project_yml_path, rendered_yml)

    return {
        "project_root": project_root,
        "team_id": team_id,
        "app_group": app_group,
        "shards": shards,
        "bundle_id": bundle_id,
        "capacity": shards * MAX_ENTRIES_PER_SHARD,
        "backup_path": backup_path,
        "app_entitlements": app_entitlements_path,
        "ext_count": len(ext_updates),
        "project_yml": project_yml_path,
        "dry_run": dry_run,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Chuyển cấu hình VNSpamShield sang chế độ Paid Apple Developer ($99/năm): "
            "bật App Groups gốc và mở rộng 6..25 CallKit Extensions."
        )
    )
    parser.add_argument(
        "--project-root",
        type=Path,
        default=Path("."),
        help="Thư mục gốc dự án VNSpamShield (mặc định: thư mục hiện tại '.')",
    )
    parser.add_argument(
        "--team-id",
        type=str,
        required=True,
        help="Apple Developer Team ID gồm 10 ký tự (xem tại developer.apple.com/account)",
    )
    parser.add_argument(
        "--app-group",
        type=str,
        default=DEFAULT_APP_GROUP,
        help=f"App Group ID đã đăng ký trên Portal (mặc định: {DEFAULT_APP_GROUP})",
    )
    parser.add_argument(
        "--shards",
        type=int,
        default=DEFAULT_SHARDS,
        help=f"Số kênh CallKit Extensions từ {MIN_SHARDS} đến {MAX_SHARDS} (mặc định: {DEFAULT_SHARDS})",
    )
    parser.add_argument(
        "--bundle-id",
        type=str,
        default=DEFAULT_BUNDLE_ID,
        help=f"Bundle Identifier app chính (mặc định: {DEFAULT_BUNDLE_ID}; extensions sẽ là <bundle-id>.ext1..N)",
    )
    parser.add_argument(
        "--backup",
        action="store_true",
        help="Sao lưu project.yml, App/Info.plist và Extensions/ vào Config/PaidDev/backup-* trước khi ghi đè",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Kiểm tra và hiển thị kế hoạch thay đổi mà không ghi file nào xuống đĩa",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        project_root, team_id, app_group, shards, bundle_id = validate_inputs(args)
        summary = apply_paid_dev_mode(
            project_root=project_root,
            team_id=team_id,
            app_group=app_group,
            shards=shards,
            bundle_id=bundle_id,
            dry_run=args.dry_run,
            create_backup=args.backup,
        )
    except Exception as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1

    mode_label = "[DRY-RUN] Dự kiến áp dụng" if summary["dry_run"] else "Đã áp dụng"
    _, app_id, tests_id = derive_bundle_ids(bundle_id)
    print(f"{mode_label} chế độ Paid Apple Developer tại: {summary['project_root']}")
    print(f"- Team ID       : {summary['team_id']}")
    print(f"- App Group ID  : {summary['app_group']}")
    print(f"- App Bundle ID : {app_id} (Tests: {tests_id})")
    print(f"- Số kênh       : {summary['shards']} Extensions (tối đa {summary['capacity']:,} số)")
    print(f"- Đã cấu hình   : App/VNSpamShield.entitlements + App/Info.plist")
    print(f"- Đã cấu hình   : Extensions/Ext1..{summary['shards']}/(Info.plist + VNSpamShieldExt*.entitlements)")
    print(f"- Đã ghi        : {summary['project_yml']}")
    if summary["backup_path"] is not None:
        print(f"- Đã sao lưu    : {summary['backup_path']}")
    print("Bước tiếp theo: chạy `xcodegen generate --spec project.yml` trên macOS/CI để sinh VNSpamShield.xcodeproj.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
