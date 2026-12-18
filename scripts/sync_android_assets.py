#!/usr/bin/env python3
"""Sync Config JSON assets, Android launcher/adaptive/notification icons, and demo screen."""

from __future__ import annotations

import argparse
import base64
from collections import deque
import html
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFilter

ROOT_DIR = Path(__file__).resolve().parent.parent
ICON_SOURCE = ROOT_DIR / "Resources" / "Assets.xcassets" / "AppIcon.appiconset" / "AppIcon-1024.png"
CONFIG_DIR = ROOT_DIR / "Config"
ANDROID_MAIN_DIR = ROOT_DIR / "android" / "app" / "src" / "main"
ANDROID_ASSETS_DIR = ANDROID_MAIN_DIR / "assets"
ANDROID_RES_DIR = ANDROID_MAIN_DIR / "res"
DEMO_OUT_PATH = ROOT_DIR / "docs" / "assets" / "demo-android-screening.png"

JSON_SYNC_PAIRS = (
    ("default_rules.json", "default_rules.json"),
    ("vn_spam_presets.json", "vn_spam_presets.json"),
)

MIPMAP_DENSITIES = (
    ("mipmap-mdpi", 48),
    ("mipmap-hdpi", 72),
    ("mipmap-xhdpi", 96),
    ("mipmap-xxhdpi", 144),
    ("mipmap-xxxhdpi", 192),
)

ADAPTIVE_ICON_XML = """<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@drawable/ic_launcher_background" />
    <foreground android:drawable="@drawable/ic_launcher_foreground" />
</adaptive-icon>
"""

LAUNCHER_BACKGROUND_XML = """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="108dp"
    android:height="108dp"
    android:viewportWidth="108"
    android:viewportHeight="108">
    <path
        android:fillColor="#0D2B52"
        android:pathData="M0,0h108v108h-108z" />
</vector>
"""

SHIELD_STAT_XML = """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="24dp"
    android:height="24dp"
    android:viewportWidth="24"
    android:viewportHeight="24">
    <path
        android:fillColor="#FFFFFF"
        android:pathData="M 12,2 Q 16.1,3.05 19.6,4.55 L 19.3,11.6 C 18.8,16.55 15.7,20.05 12,22 C 8.3,20.05 5.2,16.55 4.7,11.6 L 4.4,4.55 Q 7.9,3.05 12,2 Z" />
</vector>
"""

EDGE_CANDIDATES = (
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
)


def sync_json_assets() -> list[Path]:
    """Copy Config/*.json verbatim into android/app/src/main/assets/."""
    ANDROID_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    synced: list[Path] = []
    for src_name, dst_name in JSON_SYNC_PAIRS:
        src = CONFIG_DIR / src_name
        dst = ANDROID_ASSETS_DIR / dst_name
        if not src.is_file():
            raise FileNotFoundError(f"Missing Config asset: {src}")
        raw_bytes = src.read_bytes()
        # Validate UTF-8 JSON integrity before copying verbatim
        json.loads(raw_bytes.decode("utf-8"))
        dst.write_bytes(raw_bytes)
        synced.append(dst)
    return synced


def build_squircle_mask(size: int = 1024, supersample: int = 4) -> Image.Image:
    """Create crisp anti-aliased rounded-square alpha mask matching AppIcon bezel."""
    hi = size * supersample
    mask = Image.new("L", (hi, hi), 0)
    draw = ImageDraw.Draw(mask)
    inset = 44 * supersample
    radius = 178 * supersample
    draw.rounded_rectangle(
        (inset, inset, hi - inset - 1, hi - inset - 1),
        radius=radius,
        fill=255,
    )
    return mask.resize((size, size), Image.Resampling.LANCZOS)


def build_circle_mask(size: int = 1024, radius_px: int = 462, supersample: int = 4) -> Image.Image:
    """Create crisp anti-aliased circular alpha mask staying inside the AppIcon card."""
    hi = size * supersample
    mask = Image.new("L", (hi, hi), 0)
    draw = ImageDraw.Draw(mask)
    cx = hi // 2
    r = radius_px * supersample
    draw.ellipse((cx - r, cx - r, cx + r - 1, cx + r - 1), fill=255)
    return mask.resize((size, size), Image.Resampling.LANCZOS)


def extract_shield_rgba(src_rgb: Image.Image) -> Image.Image:
    """Flood-fill exterior cobalt pixels from AppIcon-1024.png to isolate the shield cleanly."""
    w, h = src_rgb.size
    px = src_rgb.load()
    visited = bytearray(w * h)
    queue: deque[tuple[int, int]] = deque()

    # Exterior cobalt/navy always has R < 80; the white outer shield rim jumps to R >= 224.
    for corner in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        idx = corner[1] * w + corner[0]
        if not visited[idx] and px[corner][0] < 80:
            visited[idx] = 1
            queue.append(corner)

    while queue:
        x, y = queue.popleft()
        if x > 0:
            ni = y * w + (x - 1)
            if not visited[ni] and px[x - 1, y][0] < 80:
                visited[ni] = 1
                queue.append((x - 1, y))
        if x + 1 < w:
            ni = y * w + (x + 1)
            if not visited[ni] and px[x + 1, y][0] < 80:
                visited[ni] = 1
                queue.append((x + 1, y))
        if y > 0:
            ni = (y - 1) * w + x
            if not visited[ni] and px[x, y - 1][0] < 80:
                visited[ni] = 1
                queue.append((x, y - 1))
        if y + 1 < h:
            ni = (y + 1) * w + x
            if not visited[ni] and px[x, y + 1][0] < 80:
                visited[ni] = 1
                queue.append((x, y + 1))

    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    out_px = out.load()

    for y in range(h):
        row = y * w
        for x in range(w):
            if visited[row + x]:
                continue
            r, g, b = px[x, y]
            # Check if adjacent to exterior so the 1-2px AA boundary is de-fringed cleanly
            touches_ext = (
                (x > 0 and visited[row + x - 1])
                or (x + 1 < w and visited[row + x + 1])
                or (y > 0 and visited[(y - 1) * w + x])
                or (y + 1 < h and visited[(y + 1) * w + x])
            )
            if touches_ext and r < 236:
                alpha = max(0, min(255, int(round(((r - 18.0) / 218.0) * 255.0))))
                out_px[x, y] = (244, 249, 255, alpha)
            else:
                out_px[x, y] = (r, g, b, 255)

    bbox = out.getbbox()
    if bbox is None:
        raise RuntimeError("Failed to extract shield silhouette from AppIcon-1024.png")
    return out.crop(bbox)


def build_adaptive_foreground(shield_rgba: Image.Image, canvas_size: int = 432) -> Image.Image:
    """Center extracted shield cleanly within Android 66/108dp adaptive icon safe zone."""
    # Shield occupies ~58% of the 108dp canvas (~62.6dp), comfortably inside 66dp safe zone.
    target_h = int(round(canvas_size * 0.58))
    scale = target_h / shield_rgba.height
    target_w = max(1, int(round(shield_rgba.width * scale)))
    scaled = shield_rgba.resize((target_w, target_h), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    paste_x = (canvas_size - target_w) // 2
    paste_y = (canvas_size - target_h) // 2

    # Soft dark drop shadow behind shield on #0D2B52 adaptive background
    shadow_alpha = scaled.getchannel("A").point(lambda a: int(a * 0.36))
    shadow = Image.new("RGBA", scaled.size, (3, 9, 22, 0))
    shadow.putalpha(shadow_alpha)
    shadow_layer = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    shadow_layer.paste(shadow, (paste_x, paste_y + 5))
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=6))

    canvas = Image.alpha_composite(canvas, shadow_layer)
    canvas.alpha_composite(scaled, (paste_x, paste_y))
    return canvas


def generate_android_icons() -> list[Path]:
    """Generate mipmap PNGs, adaptive icon XMLs, foreground PNG, and stat vector XML."""
    if not ICON_SOURCE.is_file():
        raise FileNotFoundError(f"Missing AppIcon source: {ICON_SOURCE}")

    generated: list[Path] = []
    with Image.open(ICON_SOURCE) as src:
        src_rgb = src.convert("RGB")
        src_rgba = src_rgb.convert("RGBA")

        squircle_mask = build_squircle_mask(src_rgb.width)
        circle_mask = build_circle_mask(src_rgb.width)

        launcher_base = src_rgba.copy()
        launcher_base.putalpha(squircle_mask)

        round_base = src_rgba.copy()
        round_base.putalpha(circle_mask)

        for folder_name, px_size in MIPMAP_DENSITIES:
            out_dir = ANDROID_RES_DIR / folder_name
            out_dir.mkdir(parents=True, exist_ok=True)

            launcher_path = out_dir / "ic_launcher.png"
            launcher_base.resize((px_size, px_size), Image.Resampling.LANCZOS).save(
                launcher_path, format="PNG", compress_level=9
            )
            generated.append(launcher_path)

            round_path = out_dir / "ic_launcher_round.png"
            round_base.resize((px_size, px_size), Image.Resampling.LANCZOS).save(
                round_path, format="PNG", compress_level=9
            )
            generated.append(round_path)

        drawable_dir = ANDROID_RES_DIR / "drawable"
        drawable_dir.mkdir(parents=True, exist_ok=True)

        shield_rgba = extract_shield_rgba(src_rgb)
        fg_img = build_adaptive_foreground(shield_rgba, canvas_size=432)
        fg_path = drawable_dir / "ic_launcher_foreground.png"
        fg_img.save(fg_path, format="PNG", compress_level=9)
        generated.append(fg_path)

    bg_xml_path = ANDROID_RES_DIR / "drawable" / "ic_launcher_background.xml"
    bg_xml_path.write_text(LAUNCHER_BACKGROUND_XML, encoding="utf-8")
    generated.append(bg_xml_path)

    stat_xml_path = ANDROID_RES_DIR / "drawable" / "ic_shield_stat.xml"
    stat_xml_path.write_text(SHIELD_STAT_XML, encoding="utf-8")
    generated.append(stat_xml_path)

    anydpi_dir = ANDROID_RES_DIR / "mipmap-anydpi-v26"
    anydpi_dir.mkdir(parents=True, exist_ok=True)
    for xml_name in ("ic_launcher.xml", "ic_launcher_round.xml"):
        p = anydpi_dir / xml_name
        p.write_text(ADAPTIVE_ICON_XML, encoding="utf-8")
        generated.append(p)

    return generated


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
) -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_dir = Path(tmpdir)
        html_file = tmp_dir / "android_demo.html"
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
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45, check=False)
        if proc.returncode != 0 or not raw_png.is_file() or raw_png.stat().st_size == 0:
            raise RuntimeError(f"Headless browser render failed (rc={proc.returncode}): {proc.stderr}")

        with Image.open(raw_png) as img:
            rgb = img.convert("RGB")
            if rgb.width >= target_w and rgb.height >= target_h:
                rgb = rgb.crop((0, 0, target_w, target_h))
            elif rgb.size != (target_w, target_h):
                rgb = rgb.resize((target_w, target_h), Image.Resampling.LANCZOS)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            rgb.save(out_path, optimize=True)


def build_android_demo_html() -> str:
    data = json.loads((CONFIG_DIR / "default_rules.json").read_text(encoding="utf-8"))
    rules = data.get("rules", [])
    counts = {
        "02489": "1.000.000 số",
        "02889": "1.000.000 số",
        "025889": "100.000 số",
        "02883": "1.000.000 số",
        "02499": "1.000.000 số",
    }
    e164_previews = {
        "02489": "+84 2489 xxx xxx · Hà Nội",
        "02889": "+84 2889 xxx xxx · TP.HCM",
        "025889": "+84 2588 9xx xxx · Khánh Hòa",
        "02883": "+84 2883 xxx xxx · TP.HCM",
        "02499": "+84 2499 xxx xxx · Hà Nội",
    }

    icon_b64 = ""
    launcher_preview = ANDROID_RES_DIR / "mipmap-xxhdpi" / "ic_launcher.png"
    if launcher_preview.is_file():
        icon_b64 = base64.b64encode(launcher_preview.read_bytes()).decode("ascii")

    rows_html = []
    for r in rules:
        prefix = html.escape(str(r.get("rawInput", "")))
        note = html.escape(str(r.get("note", "")))
        count_txt = counts.get(prefix, "100.000 số")
        sub_txt = e164_previews.get(prefix, note)
        rows_html.append(
            f"""
            <div class="rule-card">
              <div class="rule-left">
                <div class="rule-top">
                  <span class="prefix-badge">{prefix}</span>
                  <span class="count-chip">{count_txt}</span>
                </div>
                <div class="rule-meta">{html.escape(sub_txt)}</div>
              </div>
              <div class="m3-switch" aria-checked="true">
                <div class="m3-thumb">
                  <svg viewBox="0 0 16 16" fill="none" stroke="#2B5B3F" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 8.5l3 3 6-6.5"/></svg>
                </div>
              </div>
            </div>
            """
        )

    icon_tag = (
        f'<img class="brand-icon" src="data:image/png;base64,{icon_b64}" alt="VNSpamShield">'
        if icon_b64
        else '<div class="brand-icon-fallback"></div>'
    )

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 390px;
    height: 760px;
    overflow: hidden;
    background: #F4EFE6;
    color: #1C1917;
    font-family: "Segoe UI", Roboto, "Be Vietnam Pro", Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
  }}
  .screen {{
    width: 390px;
    height: 760px;
    display: flex;
    flex-direction: column;
    background: #F4EFE6;
  }}
  .status-bar {{
    height: 26px;
    padding: 6px 18px 0;
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 11.5px;
    font-weight: 700;
    color: #1C1917;
    font-variant-numeric: tabular-nums;
  }}
  .status-icons {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 10.5px;
    font-weight: 700;
    color: #292524;
  }}
  .top-app-bar {{
    padding: 10px 16px 8px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }}
  .brand-row {{
    display: flex;
    align-items: center;
    gap: 10px;
  }}
  .brand-icon {{
    width: 34px;
    height: 34px;
    border-radius: 9px;
    flex-shrink: 0;
  }}
  .app-title {{
    font-size: 20px;
    font-weight: 800;
    letter-spacing: -0.02em;
    color: #1C1917;
    line-height: 1.15;
  }}
  .app-sub {{
    font-size: 11px;
    font-weight: 600;
    color: #57534E;
    margin-top: 1px;
  }}
  .offline-pill {{
    background: #E2EFE6;
    color: #2B5B3F;
    border: 1px solid #C5DFCD;
    font-size: 11px;
    font-weight: 700;
    padding: 5px 10px;
    border-radius: 999px;
    white-space: nowrap;
  }}
  .content {{
    flex: 1;
    padding: 6px 16px 10px;
    display: flex;
    flex-direction: column;
    gap: 11px;
    overflow: hidden;
  }}
  .hero-card {{
    background: #FFFFFF;
    border: 1px solid #E3DACB;
    border-radius: 20px;
    padding: 14px 14px;
    box-shadow: 0 2px 10px rgba(28, 25, 23, 0.05);
  }}
  .hero-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }}
  .hero-brand {{
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
  }}
  .shield-circle {{
    width: 40px;
    height: 40px;
    border-radius: 12px;
    background: #2B5B3F;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
  }}
  .hero-kicker {{
    font-size: 11.5px;
    font-weight: 600;
    color: #57534E;
  }}
  .hero-count {{
    font-size: 19.5px;
    font-weight: 800;
    letter-spacing: -0.025em;
    color: #1C1917;
    font-variant-numeric: tabular-nums;
    line-height: 1.15;
    margin-top: 1px;
    white-space: nowrap;
  }}
  .role-chip {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    background: #E2F3E8;
    color: #1E5B3A;
    border: 1px solid #BFE3CC;
    border-radius: 999px;
    padding: 5px 8px;
    font-size: 10.5px;
    font-weight: 700;
    white-space: nowrap;
    flex-shrink: 0;
  }}
  .role-dot {{
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: #16A34A;
  }}
  .hero-subline {{
    margin-top: 11px;
    padding-top: 9px;
    border-top: 1px solid #EFE9DF;
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 11.5px;
    color: #57534E;
    font-weight: 500;
  }}
  .hero-subline strong {{
    color: #2B5B3F;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }}
  .progress-track {{
    margin-top: 8px;
    height: 6px;
    border-radius: 999px;
    background: #EAE3D6;
    overflow: hidden;
  }}
  .progress-fill {{
    width: 100%;
    height: 100%;
    background: linear-gradient(90deg, #2B5B3F, #3B7D57);
    border-radius: 999px;
  }}
  .actions-row {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
  }}
  .tonal-btn {{
    background: #EAE3D5;
    border: 1px solid #DCD3C2;
    border-radius: 14px;
    padding: 10px 6px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 3px;
    color: #1C1917;
    font-size: 11px;
    font-weight: 700;
    text-align: center;
    white-space: nowrap;
  }}
  .tonal-btn--accent {{
    background: #E2EFE6;
    border-color: #C4DFCC;
    color: #2B5B3F;
  }}
  .tonal-ico {{
    font-size: 14px;
    font-weight: 800;
    line-height: 1;
  }}
  .section-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 2px 2px 0;
    font-size: 12px;
    font-weight: 700;
    color: #44403C;
  }}
  .section-badge {{
    color: #2B5B3F;
    font-size: 11px;
    font-weight: 700;
  }}
  .rules-stack {{
    display: flex;
    flex-direction: column;
    gap: 8px;
  }}
  .rule-card {{
    background: #FFFFFF;
    border: 1px solid #E6DEC8;
    border-radius: 15px;
    padding: 10.5px 13px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }}
  .rule-left {{
    min-width: 0;
    flex: 1;
  }}
  .rule-top {{
    display: flex;
    align-items: center;
    gap: 7px;
  }}
  .prefix-badge {{
    font-family: "JetBrains Mono", Consolas, monospace;
    font-size: 14.5px;
    font-weight: 800;
    color: #1C1917;
    font-variant-numeric: tabular-nums;
  }}
  .count-chip {{
    background: #F4EFE6;
    border: 1px solid #E2D9C8;
    color: #44403C;
    font-size: 10.5px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 999px;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}
  .rule-meta {{
    font-size: 11px;
    color: #57534E;
    margin-top: 2px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .m3-switch {{
    width: 44px;
    height: 26px;
    border-radius: 999px;
    background: #2B5B3F;
    padding: 2px;
    display: flex;
    align-items: center;
    justify-content: flex-end;
    flex-shrink: 0;
  }}
  .m3-thumb {{
    width: 22px;
    height: 22px;
    border-radius: 50%;
    background: #FFFFFF;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .m3-thumb svg {{
    width: 13px;
    height: 13px;
  }}
  .nav-bar {{
    height: 70px;
    background: #ECE5D8;
    border-top: 1px solid #DCD3C3;
    padding: 6px 8px 10px;
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    align-items: center;
    position: relative;
  }}
  .nav-item {{
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 3px;
    color: #57534E;
    font-size: 10.5px;
    font-weight: 600;
  }}
  .nav-item--active {{
    color: #1C1917;
    font-weight: 700;
  }}
  .nav-pill {{
    width: 52px;
    height: 26px;
    border-radius: 999px;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .nav-item--active .nav-pill {{
    background: #CFE5D7;
    color: #1E462F;
  }}
  .nav-pill svg {{
    width: 18px;
    height: 18px;
  }}
  .gesture-pill {{
    position: absolute;
    bottom: 4px;
    left: 50%;
    transform: translateX(-50%);
    width: 96px;
    height: 3.5px;
    border-radius: 999px;
    background: rgba(28, 25, 23, 0.28);
  }}
</style>
</head>
<body>
<div class="screen">
  <div class="status-bar">
    <span>9:41</span>
    <span class="status-icons">
      <span>5G</span>
      <svg width="13" height="10" viewBox="0 0 16 12" fill="currentColor"><path d="M8 9.6a1.4 1.4 0 1 1 0 2.8 1.4 1.4 0 0 1 0-2.8zm-3.5-2.2a5 5 0 0 1 7 0l-1.1 1.1a3.4 3.4 0 0 0-4.8 0L4.5 7.4zm-3-2.9a9.2 9.2 0 0 1 13 0l-1.1 1.1a7.6 7.6 0 0 0-10.8 0L1.5 4.5z"/></svg>
      <svg width="18" height="10" viewBox="0 0 22 12" fill="none"><rect x="1" y="1" width="18" height="10" rx="2.5" stroke="currentColor" stroke-width="1.4"/><rect x="3" y="3" width="13.5" height="6" rx="1" fill="#2B5B3F"/><rect x="20" y="3.8" width="1.5" height="4.4" rx="0.7" fill="currentColor"/></svg>
    </span>
  </div>

  <header class="top-app-bar">
    <div class="brand-row">
      {icon_tag}
      <div>
        <div class="app-title">VNSpamShield</div>
        <div class="app-sub">Material 3 · CallScreeningService</div>
      </div>
    </div>
    <div class="offline-pill">100% Offline</div>
  </header>

  <main class="content">
    <section class="hero-card">
      <div class="hero-head">
        <div class="hero-brand">
          <div class="shield-circle">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="#FFFFFF"><path d="M12 2Q16.1 3.05 19.6 4.55L19.3 11.6C18.8 16.55 15.7 20.05 12,22C8.3 20.05 5.2 16.55 4.7 11.6L4.4 4.55Q7.9 3.05 12 2Z"/></svg>
          </div>
          <div>
            <div class="hero-kicker">Chặn cuộc gọi rác</div>
            <div class="hero-count">4.100.000 số</div>
          </div>
        </div>
        <div class="role-chip"><span class="role-dot"></span>Quyền sàng lọc: Đã bật</div>
      </div>
      <div class="hero-subline">
        <span>Chặn âm thầm trước đổ chuông</span>
        <strong>5 đầu số chặn</strong>
      </div>
      <div class="progress-track"><div class="progress-fill"></div></div>
    </section>

    <div class="actions-row">
      <div class="tonal-btn tonal-btn--accent"><span class="tonal-ico">+</span><span>Thêm đầu số</span></div>
      <div class="tonal-btn"><span class="tonal-ico">≡</span><span>Nhập hàng loạt</span></div>
      <div class="tonal-btn"><span class="tonal-ico">★</span><span>Gợi ý VN (19)</span></div>
    </div>

    <div class="section-head">
      <span>Danh sách đầu số chặn ({len(rules)})</span>
      <span class="section-badge">Không giới hạn kênh</span>
    </div>

    <section class="rules-stack">
      {''.join(rows_html)}
    </section>
  </main>

  <nav class="nav-bar">
    <div class="nav-item nav-item--active">
      <div class="nav-pill">
        <svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2Q16.1 3.05 19.6 4.55L19.3 11.6C18.8 16.55 15.7 20.05 12,22C8.3 20.05 5.2 16.55 4.7 11.6L4.4 4.55Q7.9 3.05 12 2Z"/></svg>
      </div>
      <span>Đầu số chặn</span>
    </div>
    <div class="nav-item">
      <div class="nav-pill">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
      </div>
      <span>Kiểm tra &amp; Ngoại lệ</span>
    </div>
    <div class="nav-item">
      <div class="nav-pill">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.79 1 1.51 1H21a2 2 0 0 1 0 4h-.09c-.72 0-1.25.4-1.51 1z"/></svg>
      </div>
      <span>Cài đặt</span>
    </div>
    <div class="gesture-pill"></div>
  </nav>
</div>
</body>
</html>"""


def render_demo_screenshot() -> Path:
    browser = find_browser()
    if browser is None:
        raise RuntimeError("Edge or Chrome browser not found for rendering demo-android-screening.png")
    html_doc = build_android_demo_html()
    render_html_to_png(browser, html_doc, DEMO_OUT_PATH, 390, 760, 780, 1520, scale=2)
    return DEMO_OUT_PATH


def verify_sync_state() -> None:
    """Verify Config/*.json match android/app/src/main/assets/*.json and icons exist."""
    for src_name, dst_name in JSON_SYNC_PAIRS:
        src = CONFIG_DIR / src_name
        dst = ANDROID_ASSETS_DIR / dst_name
        if not dst.is_file():
            raise SystemExit(f"Missing synced asset: {dst}")
        if src.read_bytes() != dst.read_bytes():
            raise SystemExit(f"Out of sync asset: {dst} differs from {src}")

    expected_res = [
        ANDROID_RES_DIR / "drawable" / "ic_launcher_background.xml",
        ANDROID_RES_DIR / "drawable" / "ic_launcher_foreground.png",
        ANDROID_RES_DIR / "drawable" / "ic_shield_stat.xml",
        ANDROID_RES_DIR / "mipmap-anydpi-v26" / "ic_launcher.xml",
        ANDROID_RES_DIR / "mipmap-anydpi-v26" / "ic_launcher_round.xml",
    ]
    for folder_name, _ in MIPMAP_DENSITIES:
        expected_res.append(ANDROID_RES_DIR / folder_name / "ic_launcher.png")
        expected_res.append(ANDROID_RES_DIR / folder_name / "ic_launcher_round.png")
    for p in expected_res:
        if not p.is_file():
            raise SystemExit(f"Missing Android resource: {p}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync Android assets and generate Android icons.")
    parser.add_argument("--assets-only", action="store_true", help="Only sync Config/*.json into android assets.")
    parser.add_argument("--check", action="store_true", help="Verify assets and icons are present and up to date.")
    parser.add_argument("--demo", action="store_true", help="Also render docs/assets/demo-android-screening.png.")
    args = parser.parse_args()

    if args.check:
        verify_sync_state()
        print("Android assets and resources verified in sync.")
        return 0

    synced_json = sync_json_assets()
    for p in synced_json:
        print(f"Synced {p.relative_to(ROOT_DIR)} ({p.stat().st_size} bytes)")

    if not args.assets_only:
        icons = generate_android_icons()
        print(f"Generated {len(icons)} Android icon/drawable/adaptive resources.")

    if args.demo:
        demo_path = render_demo_screenshot()
        with Image.open(demo_path) as check:
            print(f"Rendered {demo_path.relative_to(ROOT_DIR)} ({check.size[0]}x{check.size[1]}, {demo_path.stat().st_size} bytes)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
