#!/usr/bin/env python3
"""Generate source.json, manifest.plist, ota-status.json, and .nojekyll for VNSpamShield's storefront."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import re
import xml.sax.saxutils as xml_escape
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

ROOT_DIR = Path(__file__).resolve().parent.parent
PROJECT_YML = ROOT_DIR / "project.yml"
DEFAULT_RULES = ROOT_DIR / "Config" / "default_rules.json"

REPO_OWNER = "lukhachyaros"
REPO_NAME = "AntiSpam"
PAGES_BRANCH = "gh-pages"

RAW_PAGES_BASE = f"https://raw.githubusercontent.com/{REPO_OWNER}/{REPO_NAME}/{PAGES_BRANCH}"
STORE_BASE = "https://antispam.lukhachyaros.workers.dev"
RELEASE_BASE = f"https://github.com/{REPO_OWNER}/{REPO_NAME}/releases/latest/download"

IPA9_NAME = "VNSpamShield-Unsigned.ipa"
IPA6_NAME = "VNSpamShield-6Kenh-Unsigned.ipa"
SIGNED_IPA_NAME = "VNSpamShield-Signed.ipa"
ANDROID_APK_NAME = "VNSpamShield-Android.apk"

IPA9_URL = f"{RELEASE_BASE}/{IPA9_NAME}"
IPA6_URL = f"{RELEASE_BASE}/{IPA6_NAME}"
SIGNED_IPA_DIRECT_URL = f"{RAW_PAGES_BASE}/{SIGNED_IPA_NAME}"
ANDROID_DIRECT_APK_URL = f"{STORE_BASE}/{ANDROID_APK_NAME}"
ANDROID_RELEASE_APK_URL = f"{RELEASE_BASE}/{ANDROID_APK_NAME}"
ANDROID_PAGE_URL = f"{STORE_BASE}/install.html?method=android"
MANIFEST_URL = f"{STORE_BASE}/manifest.xml"
SOURCE_URL = f"{STORE_BASE}/source.json"
ICON_512_URL = f"{STORE_BASE}/assets/app-icon-512.png"
ICON_180_URL = f"{STORE_BASE}/assets/app-icon-180.png"
HERO_BANNER_URL = f"{STORE_BASE}/assets/hero-banner.png"
SCREENSHOT_URLS = [
    f"{STORE_BASE}/assets/demo-1-rules.png",
    f"{STORE_BASE}/assets/demo-2-check.png",
    f"{STORE_BASE}/assets/demo-3-ios-settings.png",
]


def read_project_metadata() -> tuple[str, str, str]:
    content = PROJECT_YML.read_text(encoding="utf-8")
    ver_match = re.search(r'MARKETING_VERSION:\s*"?([0-9]+(?:\.[0-9]+)*)"?', content)
    build_match = re.search(r'CURRENT_PROJECT_VERSION:\s*"?([0-9]+)"?', content)
    bundle_match = re.search(r'PRODUCT_BUNDLE_IDENTIFIER:\s*"?([A-Za-z0-9.\-]+)"?', content)
    version = ver_match.group(1) if ver_match else "1.0.0"
    build = build_match.group(1) if build_match else "1"
    bundle_id = bundle_match.group(1) if bundle_match else "com.vnspamshield.app"
    return version, build, bundle_id


def file_metrics(path: Path | None) -> tuple[int | None, str | None]:
    if path is None or not path.is_file():
        return None, None
    h = hashlib.sha256()
    total = 0
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
            total += len(chunk)
    return total, h.hexdigest()


def inspect_ipa_plist(path: Path | None) -> tuple[str | None, str | None, str | None]:
    """Read (CFBundleIdentifier, CFBundleShortVersionString, CFBundleVersion) inside a packaged .ipa."""
    if path is None or not path.is_file() or not zipfile.is_zipfile(path):
        return None, None, None
    with zipfile.ZipFile(path, "r") as zf:
        candidates = [
            name
            for name in zf.namelist()
            if re.fullmatch(r"Payload/[^/]+\.app/Info\.plist", name)
        ]
        if not candidates:
            return None, None, None
        info = plistlib.loads(zf.read(candidates[0]))
        if not isinstance(info, dict):
            return None, None, None
        return (
            str(info.get("CFBundleIdentifier", "")).strip() or None,
            str(info.get("CFBundleShortVersionString", "")).strip() or None,
            str(info.get("CFBundleVersion", "")).strip() or None,
        )


def build_manifest_plist(
    ipa_url: str,
    bundle_id: str,
    version: str,
    title: str = "VNSpamShield",
) -> str:
    return "\n".join(
        [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">',
            '<plist version="1.0">',
            "<dict>",
            "  <key>items</key>",
            "  <array>",
            "    <dict>",
            "      <key>assets</key>",
            "      <array>",
            "        <dict>",
            "          <key>kind</key>",
            "          <string>software-package</string>",
            "          <key>url</key>",
            f"          <string>{xml_escape.escape(ipa_url)}</string>",
            "        </dict>",
            "        <dict>",
            "          <key>kind</key>",
            "          <string>display-image</string>",
            "          <key>needs-shine</key>",
            "          <false/>",
            "          <key>url</key>",
            f"          <string>{xml_escape.escape(ICON_180_URL)}</string>",
            "        </dict>",
            "        <dict>",
            "          <key>kind</key>",
            "          <string>full-size-image</string>",
            "          <key>needs-shine</key>",
            "          <false/>",
            "          <key>url</key>",
            f"          <string>{xml_escape.escape(ICON_512_URL)}</string>",
            "        </dict>",
            "      </array>",
            "      <key>metadata</key>",
            "      <dict>",
            "        <key>bundle-identifier</key>",
            f"        <string>{xml_escape.escape(bundle_id)}</string>",
            "        <key>bundle-version</key>",
            f"        <string>{xml_escape.escape(version)}</string>",
            "        <key>kind</key>",
            "        <string>software</string>",
            "        <key>platform-identifier</key>",
            "        <string>com.apple.platform.iphoneos</string>",
            "        <key>title</key>",
            f"        <string>{xml_escape.escape(title)}</string>",
            "      </dict>",
            "    </dict>",
            "  </array>",
            "</dict>",
            "</plist>",
            "",
        ]
    )


def build_version_entry(
    version: str,
    build: str,
    iso_date: str,
    download_url: str,
    size_bytes: int | None,
    sha256_hex: str | None,
    notes: str,
) -> dict:
    entry: dict = {
        "version": version,
        "buildVersion": build,
        "date": iso_date,
        "localizedDescription": notes,
        "downloadURL": download_url,
        "size": size_bytes if size_bytes is not None else 1500000,
        "minOSVersion": "16.0",
    }
    if sha256_hex:
        entry["sha256"] = sha256_hex
    return entry


def build_source_json(
    version: str,
    build: str,
    bundle_id: str,
    iso_date: str,
    ipa9_size: int | None,
    ipa9_sha: str | None,
    ipa6_size: int | None,
    ipa6_sha: str | None,
    rules_count: int,
) -> dict:
    # AltStore, SideStore, and Feather re-sign IPAs on device, so source.json always serves clean unsigned binaries.
    primary_url = IPA9_URL
    primary_size = ipa9_size
    primary_sha = ipa9_sha

    desc_9 = (
        f"Chặn cuộc gọi rác Việt Nam trực tiếp trên iPhone (4.100.000 số mặc định từ {rules_count} đầu số cố định phổ biến). "
        "Phiên bản 9 kênh × 460.000 số tối ưu bộ nhớ cho iOS 16–27, hoạt động ngoại tuyến 100% và có chế độ thử số / ngoại lệ."
    )
    desc_6 = (
        f"Bản 6 kênh × 685.000 số (tối đa 4.110.000 số) dành cho tài khoản Free Apple ID bị giới hạn số App ID mỗi tuần. "
        f"Bao gồm đầy đủ {rules_count} đầu số mặc định, bộ kiểm tra số tức thì và danh sách ngoại lệ."
    )

    privacy_empty = {"collectedData": []}

    return {
        "name": "VNSpamShield Official",
        "subtitle": "Chặn 4,14 triệu số rác Việt Nam trên iPhone",
        "description": "Nguồn ứng dụng chính thức của VNSpamShield dành cho SideStore, AltStore và Feather. Hỗ trợ cài trực tiếp trên iPhone không cần máy tính sau lần thiết lập đầu.",
        "identifier": "com.vnspamshield.source",
        "sourceURL": SOURCE_URL,
        "website": f"https://github.com/{REPO_OWNER}/{REPO_NAME}",
        "iconURL": ICON_512_URL,
        "headerURL": HERO_BANNER_URL,
        "tintColor": "#2B5B3F",
        "featuredApps": [bundle_id],
        "apps": [
            {
                "name": "VNSpamShield (9 Kênh iOS 27)",
                "bundleIdentifier": bundle_id,
                "developerName": "VNSpamShield Community",
                "subtitle": "Khuyên dùng: 9 kênh × 460.000 số tối ưu RAM iOS 27",
                "localizedDescription": desc_9,
                "iconURL": ICON_512_URL,
                "tintColor": "#2B5B3F",
                "category": "utilities",
                "screenshots": SCREENSHOT_URLS,
                "appPermissions": {
                    "entitlements": [
                        {
                            "name": "com.apple.security.application-groups",
                            "usageDescription": "Đồng bộ danh sách đầu số chặn an toàn sang 9 kênh CallKit.",
                        }
                    ],
                    "privacy": privacy_empty,
                },
                "versions": [
                    build_version_entry(
                        version=version,
                        build=build,
                        iso_date=iso_date,
                        download_url=primary_url,
                        size_bytes=primary_size,
                        sha256_hex=primary_sha,
                        notes="Tối ưu 9 kênh × 460.000 số giúp iOS 27 nạp CallKit ổn định không vượt giới hạn RAM.",
                    )
                ],
                "version": version,
                "versionDate": iso_date,
                "versionDescription": "Tối ưu 9 kênh × 460.000 số cho iOS 27.",
                "downloadURL": primary_url,
                "size": primary_size if primary_size is not None else 1500000,
            },
            {
                "name": "VNSpamShield 6 Kênh (Tiết kiệm App ID)",
                "bundleIdentifier": f"{bundle_id}.lite6",
                "developerName": "VNSpamShield Community",
                "subtitle": "6 kênh × 685.000 số cho tài khoản Apple ID miễn phí",
                "localizedDescription": desc_6,
                "iconURL": ICON_512_URL,
                "tintColor": "#2B5B3F",
                "category": "utilities",
                "screenshots": SCREENSHOT_URLS,
                "appPermissions": {
                    "entitlements": [
                        {
                            "name": "com.apple.security.application-groups",
                            "usageDescription": "Đồng bộ danh sách đầu số chặn an toàn sang 6 kênh CallKit.",
                        }
                    ],
                    "privacy": privacy_empty,
                },
                "versions": [
                    build_version_entry(
                        version=version,
                        build=build,
                        iso_date=iso_date,
                        download_url=IPA6_URL,
                        size_bytes=ipa6_size,
                        sha256_hex=ipa6_sha,
                        notes="Phiên bản 6 kênh × 685.000 số giúp giảm số App ID khi dùng Free Apple ID.",
                    )
                ],
                "version": version,
                "versionDate": iso_date,
                "versionDescription": "Phiên bản 6 kênh × 685.000 số cho Free Apple ID.",
                "downloadURL": IPA6_URL,
                "size": ipa6_size if ipa6_size is not None else 1300000,
            },
        ],
        "news": [
            {
                "title": "VNSpamShield 9 Kênh tối ưu iOS 27 đã sẵn sàng",
                "identifier": f"vnspamshield-release-{version}-{build}",
                "caption": "Chia 9 kênh × 460.000 số giúp CallKit nạp mượt trên cả iOS 27 mới nhất.",
                "date": iso_date,
                "tintColor": "#2B5B3F",
                "imageURL": HERO_BANNER_URL,
                "appID": bundle_id,
                "notify": False,
            }
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate VNSpamShield web store artifacts.")
    parser.add_argument("--ipa9", type=Path, default=ROOT_DIR / "releases" / IPA9_NAME)
    parser.add_argument("--ipa6", type=Path, default=ROOT_DIR / "releases" / IPA6_NAME)
    parser.add_argument("--signed-ipa", type=Path, default=ROOT_DIR / "releases" / SIGNED_IPA_NAME)
    parser.add_argument("--apk", type=Path, default=ROOT_DIR / "releases" / ANDROID_APK_NAME)
    parser.add_argument("--testflight-url", type=str, default=os.environ.get("TESTFLIGHT_PUBLIC_URL", ""))
    parser.add_argument("--version", type=str, default="")
    parser.add_argument("--build", type=str, default="")
    parser.add_argument("--out-dir", type=Path, default=ROOT_DIR / "docs")
    args = parser.parse_args()

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    proj_ver, proj_build, bundle_id = read_project_metadata()
    version = args.version.strip() or proj_ver
    build = args.build.strip() or os.environ.get("GITHUB_RUN_NUMBER", "").strip() or proj_build

    rules_data = json.loads(DEFAULT_RULES.read_text(encoding="utf-8"))
    rules_count = len([r for r in rules_data.get("rules", []) if r.get("isEnabled", True)])

    ipa9_size, ipa9_sha = file_metrics(args.ipa9)
    ipa6_size, ipa6_sha = file_metrics(args.ipa6)
    signed_size, signed_sha = file_metrics(args.signed_ipa)
    apk_size, apk_sha = file_metrics(args.apk)
    signed_bid, signed_ver, _ = inspect_ipa_plist(args.signed_ipa)

    existing_status_path = out_dir / "ota-status.json"
    if (ipa9_size is None or ipa6_size is None or apk_size is None) and existing_status_path.is_file():
        try:
            prev_status = json.loads(existing_status_path.read_text(encoding="utf-8"))
            if isinstance(prev_status, dict):
                if ipa9_size is None:
                    ipa9_size = prev_status.get("unsigned9Size")
                    ipa9_sha = prev_status.get("unsigned9Sha256")
                if ipa6_size is None:
                    ipa6_size = prev_status.get("unsigned6Size")
                    ipa6_sha = prev_status.get("unsigned6Sha256")
                if apk_size is None:
                    apk_size = prev_status.get("androidApkSize")
                    apk_sha = prev_status.get("androidApkSha256")
        except Exception:
            pass

    iso_date = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    tf_url = args.testflight_url.strip()
    tf_available = tf_url.startswith("https://testflight.apple.com/")
    signed_available = signed_size is not None
    android_available = apk_size is not None

    manifest_bundle_id = signed_bid or bundle_id
    manifest_version = signed_ver or version
    manifest_plist = build_manifest_plist(
        ipa_url=SIGNED_IPA_DIRECT_URL,
        bundle_id=manifest_bundle_id,
        version=manifest_version,
        title="VNSpamShield",
    )
    (out_dir / "manifest.xml").write_text(manifest_plist, encoding="utf-8")
    (out_dir / "manifest.plist").write_text(manifest_plist, encoding="utf-8")

    source_payload = build_source_json(
        version=version,
        build=build,
        bundle_id=bundle_id,
        iso_date=iso_date,
        ipa9_size=ipa9_size,
        ipa9_sha=ipa9_sha,
        ipa6_size=ipa6_size,
        ipa6_sha=ipa6_sha,
        rules_count=rules_count,
    )
    (out_dir / "source.json").write_text(json.dumps(source_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    ota_status = {
        "signedOtaAvailable": signed_available,
        "signedBundleId": manifest_bundle_id,
        "signedIpaUrl": SIGNED_IPA_DIRECT_URL,
        "signedIpaSize": signed_size,
        "signedIpaSha256": signed_sha,
        "manifestUrl": MANIFEST_URL,
        "itmsServicesUrl": f"itms-services://?action=download-manifest&url={quote(MANIFEST_URL, safe='')}",
        "testflightAvailable": tf_available,
        "testflightUrl": tf_url,
        "unsigned9Url": IPA9_URL,
        "unsigned9Size": ipa9_size,
        "unsigned9Sha256": ipa9_sha,
        "unsigned6Url": IPA6_URL,
        "unsigned6Size": ipa6_size,
        "unsigned6Sha256": ipa6_sha,
        "androidAvailable": android_available,
        "androidApkUrl": ANDROID_DIRECT_APK_URL,
        "androidReleaseApkUrl": ANDROID_RELEASE_APK_URL,
        "androidApkSize": apk_size,
        "androidApkSha256": apk_sha,
        "androidPageUrl": ANDROID_PAGE_URL,
        "sourceJsonUrl": SOURCE_URL,
        "storeUrl": f"{STORE_BASE}/",
        "version": version,
        "build": build,
        "updatedAt": iso_date,
    }
    (out_dir / "ota-status.json").write_text(json.dumps(ota_status, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    print(
        f"Generated web store feeds in {out_dir}: "
        f"version={version} ({build}), ipa9={ipa9_size}, ipa6={ipa6_size}, "
        f"apk={apk_size}, signedOta={signed_available}, testflight={tf_available}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
