#!/usr/bin/env python3
"""Native Apple codesign multi-extension OTA signer for VNSpamShield (.ipa + .appex).

Properly provisions and signs the main `.app` container AND every nested
`PlugIns/*.appex` CallKit extension with per-target `embedded.mobileprovision`,
synthesized entitlements, and `--generate-entitlement-der` (required by iOS 17-27).

Standard library only (works for profile inspection on Windows/Linux and full
native signing on macOS).
"""

from __future__ import annotations

import argparse
import os
import plistlib
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DER_MAGIC = b"\xfa\xde\x71\x72"
APPLE_WWDR_URLS = [
    ("AppleWWDRCAG3.cer", "https://www.apple.com/certificateauthority/AppleWWDRCAG3.cer"),
    ("AppleWWDRCAG4.cer", "https://www.apple.com/certificateauthority/AppleWWDRCAG4.cer"),
    ("AppleWWDRCAG6.cer", "https://www.apple.com/certificateauthority/AppleWWDRCAG6.cer"),
]


@dataclass
class ParsedProfile:
    source_name: str
    raw_bytes: bytes
    name: str
    uuid: str
    team_id: str
    app_id_full: str
    app_id_pattern: str
    entitlements: dict[str, Any]
    provisions_all_devices: bool
    has_device_list: bool

    @property
    def is_wildcard(self) -> bool:
        return "*" in self.app_id_pattern


def parse_mobileprovision(raw_bytes: bytes, source_name: str = "profile.mobileprovision") -> ParsedProfile:
    """Extract embedded XML plist metadata from a CMS-signed `.mobileprovision` blob."""
    start = raw_bytes.find(b"<plist")
    end = raw_bytes.rfind(b"</plist>")
    if start == -1 or end == -1 or end <= start:
        xml_decl = raw_bytes.find(b"<?xml")
        if xml_decl != -1 and end != -1 and end > xml_decl:
            start = xml_decl
        else:
            raise ValueError(f"File '{source_name}' không chứa cấu trúc plist hợp lệ của .mobileprovision.")
    xml_slice = raw_bytes[start : end + len(b"</plist>")]
    plist_data = plistlib.loads(xml_slice)
    if not isinstance(plist_data, dict):
        raise ValueError(f"Plist trong '{source_name}' không phải dictionary.")

    entitlements = plist_data.get("Entitlements") or {}
    if not isinstance(entitlements, dict):
        raise ValueError(f"Thiếu Entitlements trong '{source_name}'.")

    team_ids = plist_data.get("TeamIdentifier") or []
    team_id = str(team_ids[0]).strip() if team_ids else ""
    app_id_full = str(entitlements.get("application-identifier", "")).strip()
    if not team_id and "." in app_id_full:
        team_id = app_id_full.split(".", 1)[0]
    if not team_id or not app_id_full:
        raise ValueError(f"Profile '{source_name}' thiếu TeamIdentifier hoặc application-identifier.")

    prefix_with_dot = f"{team_id}."
    app_id_pattern = app_id_full[len(prefix_with_dot) :] if app_id_full.startswith(prefix_with_dot) else app_id_full

    return ParsedProfile(
        source_name=source_name,
        raw_bytes=raw_bytes,
        name=str(plist_data.get("Name", "")),
        uuid=str(plist_data.get("UUID", "")),
        team_id=team_id,
        app_id_full=app_id_full,
        app_id_pattern=app_id_pattern,
        entitlements=dict(entitlements),
        provisions_all_devices=bool(plist_data.get("ProvisionsAllDevices", False)),
        has_device_list=bool(plist_data.get("ProvisionedDevices")),
    )


def pattern_matches(pattern: str, bundle_id: str) -> bool:
    """Return True if an Apple app-ID pattern (`*` or `com.co.*` or exact) matches `bundle_id`."""
    if pattern == "*":
        return True
    if pattern.endswith("*"):
        return bundle_id.startswith(pattern[:-1])
    return bundle_id == pattern


def load_profiles(profile_path: Path) -> list[ParsedProfile]:
    """Load either a single `.mobileprovision` file or all `.mobileprovision` files inside a `.zip`."""
    if not profile_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy profile tại: {profile_path}")
    raw = profile_path.read_bytes()
    if zipfile.is_zipfile(profile_path):
        profiles: list[ParsedProfile] = []
        with zipfile.ZipFile(profile_path, "r") as zf:
            for member in zf.infolist():
                if member.is_dir() or "__MACOSX" in member.filename:
                    continue
                if member.filename.lower().endswith(".mobileprovision"):
                    profiles.append(parse_mobileprovision(zf.read(member.filename), member.filename))
        if not profiles:
            raise ValueError(f"File zip '{profile_path}' không chứa file .mobileprovision nào.")
        return profiles
    return [parse_mobileprovision(raw, profile_path.name)]


def resolve_target_mapping(
    profiles: list[ParsedProfile],
    current_main_id: str,
    ext_suffixes: list[tuple[str, str]],
    override_main_id: str = "",
) -> tuple[str, dict[str, ParsedProfile], dict[str, str]]:
    """Resolve Bundle IDs and matching ParsedProfile for main app and every `.appex`.

    `ext_suffixes` is a list of `(ext_name, original_ext_bundle_id)`.
    Returns `(new_main_id, {target_key: profile}, {target_key: target_bundle_id})`,
    where `target_key` is `"main"` or `ext_name`.
    """
    override = override_main_id.strip()

    def derive_ext_ids(main_id: str) -> dict[str, str]:
        mapping: dict[str, str] = {"main": main_id}
        for ext_name, orig_ext_id in ext_suffixes:
            if orig_ext_id.startswith(f"{current_main_id}."):
                tail = orig_ext_id[len(current_main_id) + 1 :]
                mapping[ext_name] = f"{main_id}.{tail}"
            else:
                m = re.search(r"(\d+)$", ext_name)
                suffix = f"ext{m.group(1)}" if m else ext_name.lower()
                mapping[ext_name] = f"{main_id}.{suffix}"
        return mapping

    # Case 1: Explicit override provided
    candidate_main_id = override

    # Case 2: Determine candidate_main_id automatically when not overridden
    if not candidate_main_id:
        if len(profiles) == 1:
            prof = profiles[0]
            if not prof.is_wildcard:
                raise ValueError(
                    f"Ứng dụng có {len(ext_suffixes)} CallKit Extension nhưng profile '{prof.source_name}' "
                    f"chỉ cấp cố định 1 App ID ({prof.app_id_pattern}) không có dấu `*`. "
                    "Hãy dùng Wildcard provisioning profile (dạng `*` hoặc `com.company.*`) "
                    "hoặc đóng gói .zip gồm đủ profile cho app chính và từng .ext1..N."
                )
            if pattern_matches(prof.app_id_pattern, current_main_id):
                candidate_main_id = current_main_id
            elif prof.app_id_pattern.endswith(".*"):
                candidate_main_id = f"{prof.app_id_pattern[:-2]}.vnspamshield"
            elif prof.app_id_pattern.endswith("*"):
                candidate_main_id = f"{prof.app_id_pattern[:-1]}vnspamshield"
            else:
                candidate_main_id = current_main_id
        else:
            # Multiple profiles (zip): prefer exact match for current_main_id, else infer non-extension explicit profile, else wildcard
            exact_current = [p for p in profiles if not p.is_wildcard and p.app_id_pattern == current_main_id]
            if exact_current:
                candidate_main_id = current_main_id
            else:
                non_ext_explicit = [
                    p
                    for p in profiles
                    if not p.is_wildcard and not re.search(r"\.ext\d+$", p.app_id_pattern, flags=re.IGNORECASE)
                ]
                if len(non_ext_explicit) == 1:
                    candidate_main_id = non_ext_explicit[0].app_id_pattern
                else:
                    wildcards = [p for p in profiles if p.is_wildcard]
                    if wildcards and pattern_matches(wildcards[0].app_id_pattern, current_main_id):
                        candidate_main_id = current_main_id
                    elif wildcards and wildcards[0].app_id_pattern.endswith(".*"):
                        candidate_main_id = f"{wildcards[0].app_id_pattern[:-2]}.vnspamshield"
                    else:
                        candidate_main_id = current_main_id

    target_bundle_ids = derive_ext_ids(candidate_main_id)
    selected_profiles: dict[str, ParsedProfile] = {}

    for target_key, target_bid in target_bundle_ids.items():
        # Prefer exact non-wildcard match first, then longest wildcard prefix match
        exact = [p for p in profiles if not p.is_wildcard and p.app_id_pattern == target_bid]
        if exact:
            selected_profiles[target_key] = exact[0]
            continue
        wild = [p for p in profiles if p.is_wildcard and pattern_matches(p.app_id_pattern, target_bid)]
        if wild:
            wild.sort(key=lambda p: len(p.app_id_pattern), reverse=True)
            selected_profiles[target_key] = wild[0]
            continue
        raise ValueError(
            f"Không tìm thấy profile khớp với target '{target_key}' (Bundle ID '{target_bid}'). "
            "Nếu dùng profile riêng lẻ, cần có đủ profile cho cả app chính và từng extension `.ext1..N`."
        )

    return candidate_main_id, selected_profiles, target_bundle_ids


def synthesize_entitlements(profile: ParsedProfile, target_bundle_id: str) -> dict[str, Any]:
    """Build exact code-signing entitlements plist dict for a single Mach-O bundle."""
    ent: dict[str, Any] = dict(profile.entitlements)
    ent["application-identifier"] = f"{profile.team_id}.{target_bundle_id}"
    ent["com.apple.developer.team-identifier"] = profile.team_id
    ent["get-task-allow"] = bool(ent.get("get-task-allow", False))

    kag = ent.get("keychain-access-groups")
    if isinstance(kag, list):
        updated_kag: list[str] = []
        for item in kag:
            s = str(item)
            if s.endswith(".*"):
                updated_kag.append(s)
            elif profile.is_wildcard:
                updated_kag.append(f"{profile.team_id}.*")
            else:
                updated_kag.append(f"{profile.team_id}.{target_bundle_id}")
        ent["keychain-access-groups"] = updated_kag or [f"{profile.team_id}.*"]

    return ent


def run_cmd(cmd: list[str], *, check: bool = True, capture: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(cmd, capture_output=capture, text=True, check=False)
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"Command failed (exit {proc.returncode}): {' '.join(cmd)}\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )
    return proc


def repackage_p12_legacy(p12_path: Path, p12_password: str, work_dir: Path) -> Path:
    """Repackage a modern AES-256 PKCS#12 file into legacy Triple-DES PBE-SHA1-3DES for macOS security."""
    openssl_bin = shutil.which("openssl") or "/usr/bin/openssl"
    pem_path = work_dir / "repacked.pem"
    out_p12 = work_dir / "repacked-legacy.p12"

    unpacked = False
    for extra in (["-legacy"], []):
        proc = subprocess.run(
            [
                openssl_bin,
                "pkcs12",
                "-in",
                str(p12_path),
                *extra,
                "-nodes",
                "-passin",
                f"pass:{p12_password}",
                "-out",
                str(pem_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and pem_path.is_file():
            unpacked = True
            break
    if not unpacked:
        raise RuntimeError("Không thể giải mã .p12 bằng OpenSSL để chuyển đổi chuẩn macOS legacy.")

    exported = False
    for extra in (["-legacy"], []):
        proc = subprocess.run(
            [
                openssl_bin,
                "pkcs12",
                "-export",
                *extra,
                "-in",
                str(pem_path),
                "-out",
                str(out_p12),
                "-certpbe",
                "PBE-SHA1-3DES",
                "-keypbe",
                "PBE-SHA1-3DES",
                "-nomaciter",
                "-passout",
                f"pass:{p12_password}",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and out_p12.is_file():
            exported = True
            break
    if not exported:
        raise RuntimeError("Không thể đóng gói lại .p12 chuẩn legacy Triple-DES.")
    return out_p12


def import_apple_wwdr_intermediates(kc_path: Path, work_dir: Path) -> None:
    """Best-effort download and import Apple WWDR G3/G4/G6 intermediate certs into temporary keychain."""
    for filename, url in APPLE_WWDR_URLS:
        cer_path = work_dir / filename
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "VNSpamShield-CI/1.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = resp.read()
            if data:
                cer_path.write_bytes(data)
                subprocess.run(
                    ["/usr/bin/security", "import", str(cer_path), "-k", str(kc_path), "-T", "/usr/bin/codesign"],
                    capture_output=True,
                    check=False,
                )
        except Exception:
            continue


def sign_ipa(
    ipa_path: Path,
    p12_path: Path | None,
    p12_password: str,
    profile_path: Path,
    out_path: Path,
    *,
    override_bundle_id: str = "",
    adhoc_sign: bool = False,
) -> dict[str, Any]:
    if sys.platform != "darwin":
        raise RuntimeError("Native Apple codesign chỉ chạy được trên macOS (ví dụ GitHub Actions macos-latest).")

    if not ipa_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy IPA đầu vào: {ipa_path}")
    if not adhoc_sign and (p12_path is None or not p12_path.is_file()):
        raise FileNotFoundError(f"Không tìm thấy chứng chỉ .p12: {p12_path}")

    profiles = load_profiles(profile_path)

    with tempfile.TemporaryDirectory(prefix="vnspamshield-ota-") as tmpdir:
        work = Path(tmpdir)
        unzip_dir = work / "extracted"
        unzip_dir.mkdir(parents=True, exist_ok=True)
        run_cmd(["/usr/bin/unzip", "-q", str(ipa_path), "-d", str(unzip_dir)])

        payload_dir = unzip_dir / "Payload"
        app_bundles = [p for p in payload_dir.glob("*.app") if p.is_dir()]
        if len(app_bundles) != 1:
            raise RuntimeError(f"IPA phải chứa đúng 1 thư mục .app trong Payload/, tìm thấy: {app_bundles}")
        app_dir = app_bundles[0]

        app_plist_path = app_dir / "Info.plist"
        app_plist = plistlib.loads(app_plist_path.read_bytes())
        orig_main_id = str(app_plist.get("CFBundleIdentifier", "")).strip()
        if not orig_main_id:
            raise RuntimeError("Thiếu CFBundleIdentifier trong App Info.plist.")

        plugins_dir = app_dir / "PlugIns"
        appex_dirs = sorted([p for p in plugins_dir.glob("*.appex") if p.is_dir()]) if plugins_dir.is_dir() else []

        ext_info_entries: list[tuple[str, Path, dict[str, Any]]] = []
        ext_suffixes: list[tuple[str, str]] = []
        for ext_dir in appex_dirs:
            ext_plist_path = ext_dir / "Info.plist"
            ext_plist = plistlib.loads(ext_plist_path.read_bytes())
            ext_bid = str(ext_plist.get("CFBundleIdentifier", "")).strip()
            ext_info_entries.append((ext_dir.name, ext_dir, ext_plist))
            ext_suffixes.append((ext_dir.name, ext_bid))

        new_main_id, selected_profiles, target_bids = resolve_target_mapping(
            profiles=profiles,
            current_main_id=orig_main_id,
            ext_suffixes=ext_suffixes,
            override_main_id=override_bundle_id,
        )

        # Strip old signatures and extended attributes cleanly before signing
        for cs_dir in app_dir.rglob("_CodeSignature"):
            if cs_dir.is_dir():
                shutil.rmtree(cs_dir)
        subprocess.run(["/usr/bin/xattr", "-cr", str(app_dir)], capture_output=True, check=False)

        # Update Info.plists and embed per-target mobileprovision for main app + every .appex
        if new_main_id != orig_main_id:
            app_plist["CFBundleIdentifier"] = new_main_id
            app_plist_path.write_bytes(plistlib.dumps(app_plist, fmt=plistlib.FMT_XML))
        (app_dir / "embedded.mobileprovision").write_bytes(selected_profiles["main"].raw_bytes)

        entitlement_files: dict[str, Path] = {}
        main_ent_path = work / "main.entitlements.plist"
        main_ent_path.write_bytes(
            plistlib.dumps(synthesize_entitlements(selected_profiles["main"], new_main_id), fmt=plistlib.FMT_XML)
        )
        entitlement_files["main"] = main_ent_path

        for ext_name, ext_dir, ext_plist in ext_info_entries:
            new_ext_id = target_bids[ext_name]
            if ext_plist.get("CFBundleIdentifier") != new_ext_id:
                ext_plist["CFBundleIdentifier"] = new_ext_id
                (ext_dir / "Info.plist").write_bytes(plistlib.dumps(ext_plist, fmt=plistlib.FMT_XML))
            ext_prof = selected_profiles[ext_name]
            (ext_dir / "embedded.mobileprovision").write_bytes(ext_prof.raw_bytes)
            ext_ent_path = work / f"{ext_name}.entitlements.plist"
            ext_ent_path.write_bytes(
                plistlib.dumps(synthesize_entitlements(ext_prof, new_ext_id), fmt=plistlib.FMT_XML)
            )
            entitlement_files[ext_name] = ext_ent_path

        if adhoc_sign:
            for ext_name, ext_dir, _ in ext_info_entries:
                run_cmd(
                    [
                        "/usr/bin/codesign",
                        "--force",
                        "--sign",
                        "-",
                        "--entitlements",
                        str(entitlement_files[ext_name]),
                        "--generate-entitlement-der",
                        str(ext_dir),
                    ]
                )

            run_cmd(
                [
                    "/usr/bin/codesign",
                    "--force",
                    "--sign",
                    "-",
                    "--entitlements",
                    str(entitlement_files["main"]),
                    "--generate-entitlement-der",
                    str(app_dir),
                ]
            )
            run_cmd(["/usr/bin/codesign", "--verify", "--deep", "--strict", "-vvvv", str(app_dir)])
        else:
            assert p12_path is not None
            kc_path = work / f"sign-{secrets.token_hex(6)}.keychain-db"
            kc_pass = secrets.token_urlsafe(24)

            orig_kc_proc = run_cmd(["/usr/bin/security", "list-keychains", "-d", "user"], check=False)
            orig_keychains = [
                line.strip().strip('"')
                for line in orig_kc_proc.stdout.splitlines()
                if line.strip()
            ]

            try:
                run_cmd(["/usr/bin/security", "create-keychain", "-p", kc_pass, str(kc_path)])
                run_cmd(["/usr/bin/security", "set-keychain-settings", "-lut", "21600", str(kc_path)])
                run_cmd(["/usr/bin/security", "unlock-keychain", "-p", kc_pass, str(kc_path)])
                import_apple_wwdr_intermediates(kc_path, work)

                imp_cmd = [
                    "/usr/bin/security",
                    "import",
                    str(p12_path),
                    "-f",
                    "pkcs12",
                    "-k",
                    str(kc_path),
                    "-P",
                    p12_password,
                    "-T",
                    "/usr/bin/codesign",
                    "-T",
                    "/usr/bin/security",
                    "-A",
                ]
                imp_proc = subprocess.run(imp_cmd, capture_output=True, text=True, check=False)
                if imp_proc.returncode != 0:
                    legacy_p12 = repackage_p12_legacy(p12_path, p12_password, work)
                    run_cmd(
                        [
                            "/usr/bin/security",
                            "import",
                            str(legacy_p12),
                            "-f",
                            "pkcs12",
                            "-k",
                            str(kc_path),
                            "-P",
                            p12_password,
                            "-T",
                            "/usr/bin/codesign",
                            "-T",
                            "/usr/bin/security",
                            "-A",
                        ]
                    )

                part_proc = subprocess.run(
                    [
                        "/usr/bin/security",
                        "set-key-partition-list",
                        "-S",
                        "apple-tool:,apple:,codesign:",
                        "-s",
                        "-k",
                        kc_pass,
                        str(kc_path),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if part_proc.returncode != 0:
                    run_cmd(
                        [
                            "/usr/bin/security",
                            "set-key-partition-list",
                            "-S",
                            "apple-tool:,apple:",
                            "-s",
                            "-k",
                            kc_pass,
                            str(kc_path),
                        ]
                    )

                run_cmd(["/usr/bin/security", "list-keychains", "-d", "user", "-s", str(kc_path), *orig_keychains])

                id_proc = run_cmd(["/usr/bin/security", "find-identity", "-v", "-p", "codesigning", str(kc_path)])
                m_sha = re.search(r"([0-9A-Fa-f]{40})", id_proc.stdout)
                if not m_sha:
                    raise RuntimeError(f"Không tìm thấy chứng chỉ code signing hợp lệ trong .p12:\n{id_proc.stdout}")
                sign_sha1 = m_sha.group(1).upper()

                # Sign inside-out: extensions first, then container app with DER entitlements
                for ext_name, ext_dir, _ in ext_info_entries:
                    run_cmd(
                        [
                            "/usr/bin/codesign",
                            "--force",
                            "--sign",
                            sign_sha1,
                            "--keychain",
                            str(kc_path),
                            "--entitlements",
                            str(entitlement_files[ext_name]),
                            "--generate-entitlement-der",
                            str(ext_dir),
                        ]
                    )

                run_cmd(
                    [
                        "/usr/bin/codesign",
                        "--force",
                        "--sign",
                        sign_sha1,
                        "--keychain",
                        str(kc_path),
                        "--entitlements",
                        str(entitlement_files["main"]),
                        "--generate-entitlement-der",
                        str(app_dir),
                    ]
                )

                run_cmd(["/usr/bin/codesign", "--verify", "--deep", "--strict", "-vvvv", str(app_dir)])
            finally:
                if orig_keychains:
                    subprocess.run(
                        ["/usr/bin/security", "list-keychains", "-d", "user", "-s", *orig_keychains],
                        capture_output=True,
                        check=False,
                    )
                if kc_path.is_file():
                    subprocess.run(["/usr/bin/security", "delete-keychain", str(kc_path)], capture_output=True, check=False)

        # Verify DER entitlement magic exists inside main executable
        exec_name = str(app_plist.get("CFBundleExecutable", "VNSpamShield"))
        main_bin = (app_dir / exec_name).read_bytes()
        if DER_MAGIC not in main_bin:
            raise RuntimeError("Signed Mach-O binary thiếu Apple DER entitlement magic (0xfade7172).")

        out_path.parent.mkdir(parents=True, exist_ok=True)
        if out_path.exists():
            out_path.unlink()
        proc_zip = subprocess.run(
            ["/usr/bin/zip", "-r", "-y", "-q", str(out_path.resolve()), "Payload"],
            cwd=str(unzip_dir),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc_zip.returncode != 0 or not out_path.is_file():
            raise RuntimeError(f"Đóng gói IPA thất bại: {proc_zip.stderr}")

        return {
            "main_bundle_id": new_main_id,
            "extensions_signed": len(ext_info_entries),
            "team_id": selected_profiles["main"].team_id,
            "provisions_all_devices": selected_profiles["main"].provisions_all_devices,
            "output_bytes": out_path.stat().st_size,
        }


def run_self_test(ipa_path: Path) -> int:
    """Verify end-to-end multi-extension DER signing using a throwaway cert & wildcard profile."""
    if sys.platform != "darwin":
        raise RuntimeError("--self-test yêu cầu chạy trên macOS có /usr/bin/codesign.")
    if not ipa_path.is_file():
        raise FileNotFoundError(f"Thiếu file IPA cho --self-test: {ipa_path}")

    openssl_bin = shutil.which("openssl") or "/usr/bin/openssl"
    with tempfile.TemporaryDirectory(prefix="vnspamshield-selftest-") as tmpdir:
        tmp = Path(tmpdir)
        key_pem = tmp / "selfsign.key"
        cert_pem = tmp / "selfsign.crt"
        ext_cfg = tmp / "openssl-ext.cnf"
        p12_file = tmp / "selfsign.p12"
        prov_file = tmp / "wildcard.mobileprovision"
        signed_ipa = tmp / "selfsigned-out.ipa"
        p12_pass = "selftest-pass-123"

        ext_cfg.write_text(
            "\n".join(
                [
                    "[req]",
                    "distinguished_name = req_distinguished_name",
                    "prompt = no",
                    "x509_extensions = v3_codesign",
                    "[req_distinguished_name]",
                    "CN = VNSpamShield CI Self-Test Signer",
                    "O = VNSpamShield Test",
                    "[v3_codesign]",
                    "basicConstraints = critical, CA:FALSE",
                    "keyUsage = critical, digitalSignature",
                    "extendedKeyUsage = critical, codeSigning",
                    "subjectKeyIdentifier = hash",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        run_cmd(
            [
                openssl_bin,
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "2",
                "-config",
                str(ext_cfg),
                "-extensions",
                "v3_codesign",
                "-keyout",
                str(key_pem),
                "-out",
                str(cert_pem),
            ]
        )

        exported_p12 = False
        for extra in (["-legacy"], []):
            res_p12 = subprocess.run(
                [
                    openssl_bin,
                    "pkcs12",
                    "-export",
                    *extra,
                    "-out",
                    str(p12_file),
                    "-inkey",
                    str(key_pem),
                    "-in",
                    str(cert_pem),
                    "-certpbe",
                    "PBE-SHA1-3DES",
                    "-keypbe",
                    "PBE-SHA1-3DES",
                    "-nomaciter",
                    "-passout",
                    f"pass:{p12_pass}",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            if res_p12.returncode == 0 and p12_file.is_file():
                exported_p12 = True
                break
        if not exported_p12:
            raise RuntimeError("OpenSSL failed to export self-test PKCS#12.")

        # Part A: Verify temporary macOS keychain creation and PKCS#12 import + cleanup
        test_kc = tmp / "selftest.keychain-db"
        test_kc_pass = secrets.token_urlsafe(18)
        try:
            run_cmd(["/usr/bin/security", "create-keychain", "-p", test_kc_pass, str(test_kc)])
            run_cmd(["/usr/bin/security", "unlock-keychain", "-p", test_kc_pass, str(test_kc)])
            run_cmd(
                [
                    "/usr/bin/security",
                    "import",
                    str(p12_file),
                    "-f",
                    "pkcs12",
                    "-k",
                    str(test_kc),
                    "-P",
                    p12_pass,
                    "-T",
                    "/usr/bin/codesign",
                    "-T",
                    "/usr/bin/security",
                    "-A",
                ]
            )
            run_cmd(
                [
                    "/usr/bin/security",
                    "set-key-partition-list",
                    "-S",
                    "apple-tool:,apple:,codesign:",
                    "-s",
                    "-k",
                    test_kc_pass,
                    str(test_kc),
                ]
            )
            cert_check = run_cmd(
                ["/usr/bin/security", "find-certificate", "-c", "VNSpamShield CI Self-Test Signer", str(test_kc)]
            )
            assert "VNSpamShield CI Self-Test Signer" in cert_check.stdout
        finally:
            if test_kc.is_file():
                subprocess.run(["/usr/bin/security", "delete-keychain", str(test_kc)], capture_output=True, check=False)

        # Part B: Verify multi-extension wildcard provisioning + codesign DER signing
        synthetic_profile = {
            "AppIDName": "VNSpamShield Self-Test Wildcard",
            "Entitlements": {
                "application-identifier": "TESTTEAM99.com.testcorp.*",
                "com.apple.developer.team-identifier": "TESTTEAM99",
                "get-task-allow": False,
                "keychain-access-groups": ["TESTTEAM99.*"],
            },
            "Name": "VNSpamShield SelfTest Wildcard",
            "ProvisionsAllDevices": True,
            "TeamIdentifier": ["TESTTEAM99"],
            "UUID": "00000000-1111-2222-3333-444444444444",
        }
        prov_file.write_bytes(b"DER_STUB_HEADER" + plistlib.dumps(synthetic_profile, fmt=plistlib.FMT_XML) + b"DER_STUB_FOOTER")

        summary = sign_ipa(
            ipa_path=ipa_path,
            p12_path=None,
            p12_password="",
            profile_path=prov_file,
            out_path=signed_ipa,
            adhoc_sign=True,
        )

        assert summary["main_bundle_id"] == "com.testcorp.vnspamshield", summary
        assert summary["extensions_signed"] == 9, summary

        # Inspect output zip to verify all 10 bundles, bundle IDs, profiles, and DER entitlements
        with zipfile.ZipFile(signed_ipa, "r") as zf:
            names = set(zf.namelist())
            assert "Payload/VNSpamShield.app/embedded.mobileprovision" in names
            main_info = plistlib.loads(zf.read("Payload/VNSpamShield.app/Info.plist"))
            assert main_info["CFBundleIdentifier"] == "com.testcorp.vnspamshield"
            main_macho = zf.read(f"Payload/VNSpamShield.app/{main_info['CFBundleExecutable']}")
            assert DER_MAGIC in main_macho, "Missing DER entitlements in signed app executable"

            for idx in range(1, 10):
                ext_prefix = f"Payload/VNSpamShield.app/PlugIns/VNSpamShieldExt{idx}.appex"
                assert f"{ext_prefix}/embedded.mobileprovision" in names, f"Missing embedded.mobileprovision in Ext{idx}"
                assert f"{ext_prefix}/_CodeSignature/CodeResources" in names, f"Missing _CodeSignature in Ext{idx}"
                ext_info = plistlib.loads(zf.read(f"{ext_prefix}/Info.plist"))
                assert ext_info["CFBundleIdentifier"] == f"com.testcorp.vnspamshield.ext{idx}", ext_info
                ext_macho = zf.read(f"{ext_prefix}/{ext_info['CFBundleExecutable']}")
                assert DER_MAGIC in ext_macho, f"Missing DER entitlements in signed Ext{idx} executable"

        print(
            f"[SELF-TEST PASS] Signed main app ({summary['main_bundle_id']}) + "
            f"{summary['extensions_signed']} CallKit extensions with per-target embedded.mobileprovision, "
            "codesign --verify --deep --strict OK, DER entitlements (0xfade7172) OK."
        )
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Sign VNSpamShield multi-extension IPA with Apple codesign + DER entitlements.")
    parser.add_argument("--self-test", action="store_true", help="Run throwaway cert + wildcard profile CI verification on macOS.")
    parser.add_argument("--ipa", type=Path, required=True, help="Path to unsigned input .ipa.")
    parser.add_argument("--p12", type=Path, help="Path to Apple distribution/signing .p12.")
    parser.add_argument("--p12-password", type=str, default="", help="Password for .p12 certificate.")
    parser.add_argument("--profile", type=Path, help="Path to .mobileprovision or .zip containing profiles.")
    parser.add_argument("--out", type=Path, help="Output path for signed .ipa.")
    parser.add_argument("--bundle-id", type=str, default="", help="Optional override Bundle Identifier for main app.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.self_test:
        return run_self_test(args.ipa)
    if not args.p12 or not args.profile or not args.out:
        print("Error: --p12, --profile, and --out are required when not running --self-test.", file=sys.stderr)
        return 2

    summary = sign_ipa(
        ipa_path=args.ipa,
        p12_path=args.p12,
        p12_password=args.p12_password,
        profile_path=args.profile,
        out_path=args.out,
        override_bundle_id=args.bundle_id,
    )
    print(
        f"Signed {args.out} cleanly: main={summary['main_bundle_id']}, "
        f"extensions={summary['extensions_signed']}, team={summary['team_id']}, "
        f"bytes={summary['output_bytes']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
