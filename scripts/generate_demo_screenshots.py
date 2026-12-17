#!/usr/bin/env python3
"""Generate crisp Retina demo screenshots, QR code, and icon assets for docs/assets/."""

from __future__ import annotations

import base64
import html
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
import segno

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "docs" / "assets"
ICON_SOURCE = ROOT_DIR / "Resources" / "Assets.xcassets" / "AppIcon.appiconset" / "AppIcon-1024.png"
DEFAULT_RULES_PATH = ROOT_DIR / "Config" / "default_rules.json"
STORE_URL = "https://raw.githack.com/lukhachyaros/AntiSpam/gh-pages/index.html"

EDGE_CANDIDATES = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
]


def format_vn_number(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def load_rules_summary() -> dict:
    data = json.loads(DEFAULT_RULES_PATH.read_text(encoding="utf-8"))
    rules = data.get("rules", [])
    max_per_shard = int(data.get("maxEntriesPerShard", 460000))
    total_shards = 9
    total_capacity = max_per_shard * total_shards

    entries_by_prefix = {
        "02489": 1_000_000,
        "02889": 1_000_000,
        "025889": 100_000,
        "02883": 1_000_000,
        "02499": 1_000_000,
    }
    parsed_rules = []
    total_entries = 0
    for r in rules:
        prefix = str(r.get("rawInput", ""))
        digits_only = "".join(ch for ch in prefix if ch.isdigit())
        # National number length in Vietnam with leading 0 for these fixed-line prefixes is 11 digits (e.g., 02489xxxxxx)
        count = entries_by_prefix.get(digits_only, max(1, 10 ** max(0, 11 - len(digits_only))))
        if r.get("isEnabled", True):
            total_entries += count
        parsed_rules.append(
            {
                "rawInput": prefix,
                "note": str(r.get("note", "")),
                "isEnabled": bool(r.get("isEnabled", True)),
                "count": count,
            }
        )

    return {
        "revision": int(data.get("revision", 1)),
        "max_per_shard": max_per_shard,
        "total_shards": total_shards,
        "total_capacity": total_capacity,
        "total_entries": total_entries,
        "rules": parsed_rules,
    }


def generate_icons() -> str:
    if not ICON_SOURCE.is_file():
        raise FileNotFoundError(f"Missing AppIcon source: {ICON_SOURCE}")
    with Image.open(ICON_SOURCE) as img:
        rgb = img.convert("RGB")
        rgb.resize((512, 512), Image.Resampling.LANCZOS).save(ASSETS_DIR / "app-icon-512.png", optimize=True)
        rgb.resize((180, 180), Image.Resampling.LANCZOS).save(ASSETS_DIR / "app-icon-180.png", optimize=True)
    return base64.b64encode(ICON_SOURCE.read_bytes()).decode("ascii")


def generate_qr_code() -> str:
    qr = segno.make(STORE_URL, error="M")
    target_path = ASSETS_DIR / "qr-install.png"
    with tempfile.TemporaryDirectory() as tmpdir:
        raw_path = Path(tmpdir) / "qr-raw.png"
        qr.save(str(raw_path), scale=12, border=3, dark="#1C1917", light="#FFFFFF")
        with Image.open(raw_path) as qr_img:
            qr_rgb = qr_img.convert("RGB")
            canvas = Image.new("RGB", (360, 360), "#FFFFFF")
            # Resize sharply with NEAREST so QR edges never blur
            scaled = qr_rgb.resize((328, 328), Image.Resampling.NEAREST)
            canvas.paste(scaled, (16, 16))
            canvas.save(target_path, optimize=True)
    return base64.b64encode(target_path.read_bytes()).decode("ascii")


def find_browser() -> Path | None:
    for candidate in EDGE_CANDIDATES:
        if candidate.is_file():
            return candidate
    for cmd in ("msedge", "google-chrome", "chromium"):
        found = shutil.which(cmd)
        if found:
            return Path(found)
    return None


def render_html_to_png(
    browser: Path,
    html_content: str,
    out_path: Path,
    viewport_w: int,
    viewport_h: int,
    target_w: int,
    target_h: int,
    scale: int = 2,
) -> bool:
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_dir = Path(tmpdir)
        html_file = tmp_dir / "page.html"
        raw_png = tmp_dir / "capture.png"
        profile_dir = tmp_dir / "profile"
        html_file.write_text(html_content, encoding="utf-8")

        cmd = [
            str(browser),
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--hide-scrollbars",
            f"--user-data-dir={profile_dir}",
            f"--force-device-scale-factor={scale}",
            f"--window-size={viewport_w + 120},{viewport_h + 160}",
            f"--screenshot={raw_png}",
            html_file.as_uri(),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45, check=False)
        except Exception:
            return False

        if proc.returncode != 0 or not raw_png.is_file() or raw_png.stat().st_size == 0:
            return False

        with Image.open(raw_png) as img:
            rgb = img.convert("RGB")
            if rgb.width >= target_w and rgb.height >= target_h:
                rgb = rgb.crop((0, 0, target_w, target_h))
            elif rgb.size != (target_w, target_h):
                rgb = rgb.resize((target_w, target_h), Image.Resampling.LANCZOS)
            rgb.save(out_path, optimize=True)
        return True


def build_shared_ios_css() -> str:
    return """
    * { box-sizing: border-box; margin: 0; padding: 0; }
    html, body {
      width: 390px;
      height: 760px;
      overflow: hidden;
      background: #F2F2F7;
      color: #111827;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif;
      -webkit-font-smoothing: antialiased;
    }
    .screen {
      width: 390px;
      height: 760px;
      display: flex;
      flex-direction: column;
      background: #F2F2F7;
    }
    .nav {
      padding: 16px 18px 10px;
      background: rgba(249, 249, 251, 0.94);
      border-bottom: 1px solid #E5E5EA;
    }
    .nav--center {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 16px 18px 12px;
    }
    .nav__back {
      color: #007AFF;
      font-size: 16px;
      font-weight: 500;
      display: inline-flex;
      align-items: center;
      gap: 4px;
    }
    .nav__title-lg {
      font-size: 28px;
      font-weight: 700;
      letter-spacing: -0.02em;
      color: #111827;
    }
    .nav__title-sm {
      font-size: 17px;
      font-weight: 600;
      color: #111827;
    }
    .content {
      flex: 1;
      padding: 12px 16px;
      display: flex;
      flex-direction: column;
      gap: 12px;
      overflow: hidden;
    }
    .card {
      background: #FFFFFF;
      border-radius: 16px;
      padding: 14px 16px;
      border: 1px solid rgba(17, 24, 39, 0.06);
    }
    .section-head {
      font-size: 13px;
      font-weight: 600;
      color: #6B7280;
      padding: 2px 6px 0;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .tabbar {
      height: 62px;
      background: rgba(255, 255, 255, 0.96);
      border-top: 1px solid #D1D5DB;
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      align-items: center;
      padding: 4px 6px 6px;
    }
    .tab {
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 3px;
      color: #6B7280;
      font-size: 11px;
      font-weight: 500;
    }
    .tab--active {
      color: #007AFF;
      font-weight: 600;
    }
    .tab svg { width: 22px; height: 22px; }
    """


def tabbar_html(active_index: int) -> str:
    tabs = [
        (
            "Đầu số chặn",
            '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2L4 5.5v6.2c0 5 3.4 9.5 8 10.8 4.6-1.3 8-5.8 8-10.8V5.5L12 2zm0 2.3V20c-3.4-1.2-5.8-4.7-5.8-8.4V6.9L12 4.3z"/></svg>',
        ),
        (
            "Kiểm tra & Ngoại lệ",
            '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2L4 5.5v6.2c0 5 3.4 9.5 8 10.8 4.6-1.3 8-5.8 8-10.8V5.5L12 2z"/><path d="M9 12.5l2 2 4-4"/></svg>',
        ),
        (
            "Kênh & Cài đặt",
            '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.79 1 1.51 1H21a2 2 0 0 1 0 4h-.09c-.72 0-1.25.4-1.51 1z"/></svg>',
        ),
    ]
    out = ['<footer class="tabbar">']
    for idx, (label, icon) in enumerate(tabs):
        cls = "tab tab--active" if idx == active_index else "tab"
        out.append(f'<div class="{cls}">{icon}<span>{html.escape(label)}</span></div>')
    out.append("</footer>")
    return "".join(out)


def build_demo1_html(summary: dict) -> str:
    total_str = format_vn_number(summary["total_entries"])
    cap_str = format_vn_number(summary["total_capacity"])
    pct = min(100.0, (summary["total_entries"] / max(1, summary["total_capacity"])) * 100.0)

    rule_rows = []
    for r in summary["rules"]:
        prefix = html.escape(r["rawInput"])
        note = html.escape(r["note"])
        count = format_vn_number(r["count"])
        rule_rows.append(
            f"""
            <div class="rule-row">
              <div class="rule-left">
                <div class="rule-prefix">{prefix} <span class="rule-count">{count} số</span></div>
                <div class="rule-note">{note}</div>
              </div>
              <div class="ios-toggle ios-toggle--on"><span></span></div>
            </div>
            """
        )

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<style>
{build_shared_ios_css()}
.hero-top {{ display: flex; align-items: center; gap: 11px; }}
.shield-badge {{
  width: 44px; height: 44px; border-radius: 12px; flex-shrink: 0;
  background: linear-gradient(135deg, #007AFF, #4F46E5);
  display: flex; align-items: center; justify-content: center; color: #FFFFFF;
}}
.hero-meta small {{ font-size: 12px; color: #6B7280; display: block; font-weight: 500; }}
.hero-meta strong {{ font-size: 21px; font-weight: 700; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }}
.pill-ok {{
  margin-left: auto;
  display: inline-flex; align-items: center; gap: 6px;
  background: rgba(22, 163, 74, 0.13); color: #15803D;
  font-size: 12px; font-weight: 600; padding: 5px 10px; border-radius: 999px;
  white-space: nowrap;
}}
.pill-ok i {{ width: 7px; height: 7px; border-radius: 50%; background: #16A34A; display: inline-block; }}
.cap-row {{ display: flex; justify-content: space-between; font-size: 12px; color: #6B7280; margin-top: 12px; }}
.cap-row strong {{ color: #111827; font-variant-numeric: tabular-nums; }}
.bar-bg {{ height: 7px; background: #E5E7EB; border-radius: 999px; overflow: hidden; margin-top: 6px; }}
.bar-fg {{ height: 100%; width: {pct:.1f}%; background: #16A34A; border-radius: 999px; }}
.sync-btn {{
  margin-top: 12px; width: 100%; border-radius: 12px; background: #007AFF; color: #FFFFFF;
  font-size: 14px; font-weight: 600; text-align: center; padding: 11px 12px;
  display: flex; align-items: center; justify-content: center; gap: 8px;
}}
.sync-status {{
  margin-top: 9px; font-size: 12px; color: #15803D; font-weight: 600;
  display: flex; align-items: center; gap: 6px;
}}
.quick-actions {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }}
.qa-btn {{
  background: #FFFFFF; border-radius: 12px; padding: 10px 8px; text-align: center;
  border: 1px solid rgba(17,24,39,0.06); font-size: 12px; font-weight: 600; color: #007AFF;
  display: flex; flex-direction: column; align-items: center; gap: 4px;
}}
.rules-list {{ padding: 4px 14px; }}
.rule-row {{
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 9px 0; border-bottom: 1px solid #F1F5F9;
}}
.rule-row:last-child {{ border-bottom: none; }}
.rule-prefix {{ font-size: 15px; font-weight: 700; color: #111827; font-variant-numeric: tabular-nums; }}
.rule-count {{ font-size: 11px; font-weight: 600; color: #6B7280; background: #F3F4F6; padding: 2px 7px; border-radius: 999px; margin-left: 6px; }}
.rule-note {{ font-size: 12px; color: #6B7280; margin-top: 2px; }}
.ios-toggle {{ width: 44px; height: 26px; border-radius: 999px; background: #34C759; padding: 2px; display: flex; justify-content: flex-end; flex-shrink: 0; }}
.ios-toggle span {{ width: 22px; height: 22px; border-radius: 50%; background: #FFFFFF; box-shadow: 0 1px 3px rgba(0,0,0,0.2); }}
</style>
</head>
<body>
<div class="screen">
  <header class="nav"><div class="nav__title-lg">VNSpamShield</div></header>
  <main class="content">
    <section class="card">
      <div class="hero-top">
        <div class="shield-badge">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor"><path d="M12 2L4 5.5v6.2c0 5 3.4 9.5 8 10.8 4.6-1.3 8-5.8 8-10.8V5.5L12 2zm0 2.3V20c-3.4-1.2-5.8-4.7-5.8-8.4V6.9L12 4.3z"/></svg>
        </div>
        <div class="hero-meta">
          <small>Tổng số đang chặn</small>
          <strong>{total_str} số</strong>
        </div>
        <div class="pill-ok"><i></i>Kênh bật: 9 / 9</div>
      </div>
      <div class="cap-row">
        <span>Dung lượng 9 kênh CallKit</span>
        <strong>{total_str} / {cap_str}</strong>
      </div>
      <div class="bar-bg"><div class="bar-fg"></div></div>
      <div class="sync-btn">Đồng bộ vào iPhone ngay</div>
      <div class="sync-status">Đã đồng bộ qua App Group</div>
    </section>

    <div class="quick-actions">
      <div class="qa-btn"><span>+</span><span>Thêm đầu số</span></div>
      <div class="qa-btn"><span>≡</span><span>Thêm hàng loạt</span></div>
      <div class="qa-btn"><span>VN</span><span>Gợi ý VN</span></div>
    </div>

    <div class="section-head"><span>Danh sách đầu số chặn ({len(summary['rules'])})</span><span>Đã đồng bộ</span></div>
    <section class="card rules-list">
      {''.join(rule_rows)}
    </section>
  </main>
  {tabbar_html(0)}
</div>
</body>
</html>"""


def build_demo2_html() -> str:
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<style>
{build_shared_ios_css()}
.input-row {{
  display: flex; align-items: center; gap: 10px;
}}
.input-box {{
  flex: 1; font-size: 16px; font-weight: 600; color: #111827; font-variant-numeric: tabular-nums;
}}
.paste-chip {{
  background: rgba(0, 122, 255, 0.12); color: #007AFF;
  font-size: 12px; font-weight: 600; padding: 5px 10px; border-radius: 999px;
}}
.verdict {{
  margin-top: 12px; border-radius: 12px; padding: 12px 13px;
}}
.verdict--block {{
  background: rgba(239, 68, 68, 0.08);
  border: 1px solid rgba(239, 68, 68, 0.25);
}}
.verdict__title {{ font-size: 14px; font-weight: 700; color: #DC2626; }}
.verdict__e164 {{ font-family: Consolas, monospace; font-size: 12px; color: #4B5563; margin-top: 4px; }}
.verdict__rule {{
  margin-top: 8px; padding-top: 8px; border-top: 1px solid rgba(239, 68, 68, 0.18);
  font-size: 12px; color: #374151; line-height: 1.45;
}}
.verdict--safe {{
  background: rgba(22, 163, 74, 0.08);
  border: 1px solid rgba(22, 163, 74, 0.25);
}}
.verdict--safe .verdict__title {{ color: #15803D; }}
.wl-row {{
  display: flex; justify-content: space-between; align-items: center;
  padding: 10px 0; border-bottom: 1px solid #F1F5F9;
}}
.wl-row:last-child {{ border-bottom: none; }}
.wl-num {{ font-size: 15px; font-weight: 600; color: #111827; font-variant-numeric: tabular-nums; }}
.wl-note {{ font-size: 12px; color: #6B7280; margin-top: 2px; }}
.wl-tag {{
  font-size: 11px; font-weight: 600; color: #15803D;
  background: rgba(22, 163, 74, 0.12); padding: 4px 8px; border-radius: 999px;
}}
</style>
</head>
<body>
<div class="screen">
  <header class="nav"><div class="nav__title-lg">Kiểm tra &amp; Ngoại lệ</div></header>
  <main class="content">
    <div class="section-head"><span>Kiểm tra số tức thì</span><span>CallKit Offline</span></div>
    <section class="card">
      <div class="input-row">
        <div class="input-box">02489123456</div>
        <div class="paste-chip">Dán</div>
      </div>
      <div class="verdict verdict--block">
        <div class="verdict__title">SẼ BỊ CHẶN TỰ ĐỘNG tại Kênh 1</div>
        <div class="verdict__e164">Chuẩn E.164: +84 248 912 3456</div>
        <div class="verdict__rule">Khớp đầu số: <strong>02489</strong> — Đầu số spam cố định Hà Nội. Số gọi đến sẽ bị chặn âm thầm trước khi đổ chuông.</div>
      </div>
    </section>

    <div class="section-head"><span>Số bảo vệ (Ngoại lệ / Whitelist)</span><span>2 số</span></div>
    <section class="card" style="padding: 6px 16px;">
      <div class="wl-row">
        <div>
          <div class="wl-num">02489999999</div>
          <div class="wl-note">Ví dụ: Số giao dịch riêng muốn giữ lại</div>
        </div>
        <div class="wl-tag">Được phép gọi</div>
      </div>
      <div class="wl-row">
        <div>
          <div class="wl-num">+84 28 8911 2233</div>
          <div class="wl-note">Ví dụ: Khách hàng trong dải đầu số chặn</div>
        </div>
        <div class="wl-tag">Được phép gọi</div>
      </div>
    </section>

    <section class="card">
      <div class="verdict verdict--safe" style="margin-top: 0;">
        <div class="verdict__title">Được phép gọi (Ngoại lệ được bảo vệ)</div>
        <div class="verdict__e164">Chuẩn E.164: +84 248 999 9999</div>
        <div class="verdict__rule">Số này đã được tự động tách khỏi dãy số chặn trước khi nạp vào Kênh 1.</div>
      </div>
    </section>
  </main>
  {tabbar_html(1)}
</div>
</body>
</html>"""


def build_demo3_html() -> str:
    rows = []
    per_channel = [
        ("Kênh 1", "02489 · 460.000 số"),
        ("Kênh 2", "02489 · 460.000 số"),
        ("Kênh 3", "02489 + 02889 · 460.000 số"),
        ("Kênh 4", "02889 · 460.000 số"),
        ("Kênh 5", "02889 + 025889 + 02883 · 460.000 số"),
        ("Kênh 6", "02883 · 460.000 số"),
        ("Kênh 7", "02883 + 02499 · 460.000 số"),
        ("Kênh 8", "02499 · 460.000 số"),
        ("Kênh 9", "02499 · 420.000 số"),
    ]
    for ch_name, detail in per_channel:
        rows.append(
            f"""
            <div class="ios-row">
              <div>
                <div class="ios-title">VNSpamShield - {ch_name}</div>
                <div class="ios-sub">{detail}</div>
              </div>
              <div class="ios-toggle"><span></span></div>
            </div>
            """
        )

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<style>
{build_shared_ios_css()}
.settings-card {{ padding: 6px 14px; }}
.ios-row {{
  display: flex; align-items: center; justify-content: space-between;
  padding: 12px 0; border-bottom: 1px solid #F1F5F9;
}}
.ios-row:last-child {{ border-bottom: none; }}
.ios-title {{ font-size: 14px; font-weight: 600; color: #111827; }}
.ios-sub {{ font-size: 11px; color: #6B7280; margin-top: 1px; font-variant-numeric: tabular-nums; }}
.ios-toggle {{ width: 42px; height: 25px; border-radius: 999px; background: #34C759; padding: 2px; display: flex; justify-content: flex-end; flex-shrink: 0; }}
.ios-toggle span {{ width: 21px; height: 21px; border-radius: 50%; background: #FFFFFF; box-shadow: 0 1px 3px rgba(0,0,0,0.2); }}
.ios-foot {{ font-size: 12px; color: #6B7280; padding: 2px 6px; line-height: 1.45; }}
</style>
</head>
<body>
<div class="screen">
  <header class="nav nav--center">
    <div class="nav__back">‹ Điện thoại</div>
    <div class="nav__title-sm">Chặn cuộc gọi &amp; ID</div>
    <div style="width: 68px;"></div>
  </header>
  <main class="content" style="gap: 8px;">
    <div class="section-head"><span>Cài đặt iPhone → Ứng dụng → Điện thoại</span><span>9 / 9 Bật</span></div>
    <section class="card settings-card">
      {''.join(rows)}
    </section>
    <p class="ios-foot">Các ứng dụng này không thể truy cập bất kỳ thông tin nào về cuộc gọi đến của bạn. Chặn hoàn toàn 100% trên máy (Offline).</p>
  </main>
</div>
</body>
</html>"""


def build_hero_banner_html(icon_b64: str, qr_b64: str, summary: dict) -> str:
    total_str = format_vn_number(summary["total_entries"])
    cap_str = format_vn_number(summary["total_capacity"])
    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<style>
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
html, body {{
  width: 640px;
  height: 280px;
  overflow: hidden;
  background: #F4EFE6;
  color: #1C1917;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
}}
.wrap {{
  width: 640px;
  height: 280px;
  padding: 22px 28px;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 156px;
  gap: 20px;
  align-items: center;
  background: linear-gradient(135deg, #F6F3EC 0%, #EDE7DA 100%);
  border: 1px solid #DCD5C7;
  border-radius: 16px;
}}
.brand {{
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}}
.brand img {{
  width: 48px;
  height: 48px;
  border-radius: 12px;
  box-shadow: 0 2px 6px rgba(28, 25, 23, 0.14);
}}
.brand-name {{ font-size: 24px; font-weight: 800; letter-spacing: -0.02em; color: #1C1917; }}
.brand-sub {{ font-size: 12px; font-weight: 600; color: #2B5B3F; margin-top: 2px; }}
.headline {{
  font-size: 19px;
  font-weight: 700;
  line-height: 1.24;
  color: #1C1917;
  margin-bottom: 8px;
}}
.desc {{
  font-size: 12.5px;
  line-height: 1.46;
  color: #44403C;
  margin-bottom: 12px;
}}
.facts {{
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}}
.fact {{
  background: #FFFFFF;
  border: 1px solid #D6CEC0;
  color: #1C1917;
  font-size: 10px;
  font-weight: 600;
  padding: 5px 8px;
  border-radius: 7px;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}}
.qr-card {{
  background: #FFFFFF;
  border: 1px solid #D6CEC0;
  border-radius: 14px;
  padding: 12px;
  text-align: center;
}}
.qr-card img {{
  width: 122px;
  height: 122px;
  display: block;
  margin: 0 auto 8px;
}}
.qr-label {{
  font-size: 11px;
  font-weight: 700;
  color: #1C1917;
  line-height: 1.3;
}}
.qr-sub {{
  font-size: 10px;
  color: #57534E;
  margin-top: 2px;
}}
</style>
</head>
<body>
<div class="wrap">
  <div>
    <div class="brand">
      <img src="data:image/png;base64,{icon_b64}" alt="VNSpamShield">
      <div>
        <div class="brand-name">VNSpamShield</div>
        <div class="brand-sub">Ứng dụng chặn cuộc gọi rác Việt Nam trên iPhone</div>
      </div>
    </div>
    <div class="headline">Chặn {total_str} số rác tự động, cài trực tiếp trên iPhone</div>
    <div class="desc">Chặn 5 đầu số cố định rác phổ biến (02489, 02889, 025889, 02883, 02499) hoạt động hoàn toàn trên máy, không gửi nhật ký cuộc gọi ra ngoài.</div>
    <div class="facts">
      <div class="fact">9 kênh CallKit</div>
      <div class="fact">{total_str} / {cap_str} số</div>
      <div class="fact">100% Offline</div>
      <div class="fact">Không cần máy tính</div>
    </div>
  </div>
  <div class="qr-card">
    <img src="data:image/png;base64,{qr_b64}" alt="Mã QR cài đặt">
    <div class="qr-label">Quét Camera iPhone</div>
    <div class="qr-sub">Mở trang cài trực tiếp Safari</div>
  </div>
</div>
</body>
</html>"""


def pil_fallback_screens(summary: dict) -> None:
    """Clean PIL fallback if headless Chromium/Edge is not available."""
    font = ImageFont.load_default()
    for name, title in [
        ("demo-1-rules.png", f"VNSpamShield - {format_vn_number(summary['total_entries'])} so"),
        ("demo-2-check.png", "Kiem tra & Ngoai le - 02489123456"),
        ("demo-3-ios-settings.png", "Cai dat Chan cuoc goi & ID - 9/9 Kenh bat"),
    ]:
        img = Image.new("RGB", (780, 1520), "#F2F2F7")
        draw = ImageDraw.Draw(img)
        draw.text((40, 60), title, fill="#111827", font=font)
        img.save(ASSETS_DIR / name, optimize=True)

    hero = Image.new("RGB", (1280, 560), "#F4EFE6")
    draw = ImageDraw.Draw(hero)
    draw.text((60, 80), "VNSpamShield - Chan cuoc goi rac Viet Nam", fill="#1C1917", font=font)
    hero.save(ASSETS_DIR / "hero-banner.png", optimize=True)


def main() -> int:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    summary = load_rules_summary()
    icon_b64 = generate_icons()
    qr_b64 = generate_qr_code()
    browser = find_browser()

    if browser is None:
        print("Warning: Edge/Chrome not found; generating PIL fallback images.")
        pil_fallback_screens(summary)
        return 0

    targets = [
        ("demo-1-rules.png", build_demo1_html(summary), 390, 760, 780, 1520),
        ("demo-2-check.png", build_demo2_html(), 390, 760, 780, 1520),
        ("demo-3-ios-settings.png", build_demo3_html(), 390, 760, 780, 1520),
        ("hero-banner.png", build_hero_banner_html(icon_b64, qr_b64, summary), 640, 280, 1280, 560),
    ]

    for filename, doc, vw, vh, tw, th in targets:
        out_path = ASSETS_DIR / filename
        ok = render_html_to_png(browser, doc, out_path, vw, vh, tw, th, scale=2)
        if not ok:
            raise RuntimeError(f"Failed rendering {filename} with headless browser {browser}")
        with Image.open(out_path) as check:
            print(f"Generated {out_path.relative_to(ROOT_DIR)} ({check.size[0]}x{check.size[1]}, {out_path.stat().st_size} bytes)")

    for extra in ("app-icon-512.png", "app-icon-180.png", "qr-install.png"):
        p = ASSETS_DIR / extra
        with Image.open(p) as check:
            print(f"Generated {p.relative_to(ROOT_DIR)} ({check.size[0]}x{check.size[1]}, {p.stat().st_size} bytes)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
