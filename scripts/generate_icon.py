#!/usr/bin/env python3
"""Generate the 1024x1024 iOS AppIcon PNG for VNSpamShield using Python stdlib only."""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

SIZE = 1024
CENTER = SIZE / 2.0


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = clamp((x - edge0) / (edge1 - edge0))
    return t * t * (3.0 - 2.0 * t)


def mix(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def mix_rgb(c1: tuple[float, float, float], c2: tuple[float, float, float], t: float) -> tuple[float, float, float]:
    return (
        c1[0] + (c2[0] - c1[0]) * t,
        c1[1] + (c2[1] - c1[1]) * t,
        c1[2] + (c2[2] - c1[2]) * t,
    )


def sd_rounded_box(px: float, py: float, bx: float, by: float, r: float) -> float:
    qx = abs(px) - bx + r
    qy = abs(py) - by + r
    ox = max(qx, 0.0)
    oy = max(qy, 0.0)
    return math.hypot(ox, oy) + min(max(qx, qy), 0.0) - r


def sd_segment(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    pax = px - ax
    pay = py - ay
    bax = bx - ax
    bay = by - ay
    denom = bax * bax + bay * bay
    h = clamp((pax * bax + pay * bay) / denom) if denom > 0.0 else 0.0
    dx = pax - bax * h
    dy = pay - bay * h
    return math.hypot(dx, dy)


def build_shield_half_contour() -> list[tuple[float, float]]:
    """Build right-half base contour points (x >= 0) in absolute pixel offsets from CENTER."""
    pts: list[tuple[float, float]] = []
    # Top arch from peak (0, -296) to shoulder (232, -242)
    arch_steps = 8
    for i in range(arch_steps + 1):
        t = i / arch_steps
        x = 232.0 * t
        y = -296.0 + 54.0 * (t ** 1.35)
        pts.append((x, y))

    # Upper side taper from (232, -242) to (222, -32)
    pts.append((227.0, -137.0))
    pts.append((222.0, -32.0))

    # Lower shield curve from (222, -32) to bottom tip (0, 306)
    lower_steps = 16
    for i in range(1, lower_steps + 1):
        t = i / lower_steps
        x = 222.0 * ((1.0 - t * t) ** 0.85)
        y = -32.0 + 338.0 * t
        pts.append((x, y))

    return pts


SHIELD_CONTOUR = build_shield_half_contour()
SHIELD_SEGMENTS = [
    (SHIELD_CONTOUR[i][0], SHIELD_CONTOUR[i][1], SHIELD_CONTOUR[i + 1][0], SHIELD_CONTOUR[i + 1][1])
    for i in range(len(SHIELD_CONTOUR) - 1)
]


def point_in_half_shield(px: float, dy: float) -> bool:
    """Fast inside/outside test for symmetric half-shield base contour (px >= 0)."""
    if px > 232.0 or dy < -296.0 or dy > 306.0:
        return False
    y_top = -296.0 + 54.0 * ((px / 232.0) ** 1.35)
    if dy < y_top:
        return False
    if dy <= -32.0:
        t = (dy + 242.0) / 210.0
        hw = 232.0 - 10.0 * clamp(t)
        return px <= hw
    t = (dy + 32.0) / 338.0
    hw = 222.0 * ((max(0.0, 1.0 - t * t)) ** 0.85)
    return px <= hw


def sd_shield_base(dx: float, dy: float) -> float:
    """Exact signed distance to the symmetric base shield contour."""
    px = abs(dx)
    min_d2 = 1e18
    for ax, ay, bx, by in SHIELD_SEGMENTS:
        pax = px - ax
        pay = dy - ay
        bax = bx - ax
        bay = by - ay
        denom = bax * bax + bay * bay
        h = (pax * bax + pay * bay) / denom
        if h < 0.0:
            h = 0.0
        elif h > 1.0:
            h = 1.0
        ex = pax - bax * h
        ey = pay - bay * h
        d2 = ex * ex + ey * ey
        if d2 < min_d2:
            min_d2 = d2
    d = math.sqrt(min_d2)
    return -d if point_in_half_shield(px, dy) else d


def sd_phone_handset(dx: float, dy: float) -> float:
    """Signed distance to a classic tilted telephone handset centered near (0, -8)."""
    # Shift slightly up to center inside the shield visual weight
    sx = dx
    sy = dy + 8.0

    # Rotate -42 deg so earpiece is upper-left, mouthpiece is lower-right,
    # and the curved spine sweeps along the lower-left (classic phone.fill silhouette).
    cos_a = 0.7431448255
    sin_a = -0.6691306064
    u = sx * cos_a - sy * sin_a
    v = -(sx * sin_a + sy * cos_a)

    # Curved handle spine: circular arc centered at (0, 152), radius 198, u in [-106, 106]
    au = abs(u)
    arc_cx = 0.0
    arc_cy = 152.0
    arc_r = 198.0
    vx = au - arc_cx
    vy = v - arc_cy
    max_sin = 0.535  # ~sin(32.3 deg)
    dist_center = math.hypot(vx, vy)
    if dist_center > 1e-5:
        sin_t = vx / dist_center
        cos_t = -vy / dist_center
        if sin_t <= max_sin and cos_t > 0.0:
            d_spine = abs(dist_center - arc_r) - 19.5
        else:
            ex = arc_r * max_sin
            ey = arc_cy - arc_r * math.sqrt(1.0 - max_sin * max_sin)
            d_spine = math.hypot(au - ex, v - ey) - 19.5
    else:
        d_spine = arc_r - 19.5

    # Earpiece & mouthpiece caps at u = +/- 108, v = -4, tilted slightly inward
    cap_u = au - 108.0
    cap_v = v + 4.0
    c_c = 0.9612616959
    c_s = 0.2756373558
    ru = cap_u * c_c - cap_v * c_s
    rv = cap_u * c_s + cap_v * c_c
    d_cap = sd_rounded_box(ru, rv, 29.0, 30.0, 14.0)

    return min(d_spine, d_cap)


def generate_icon(output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Palette (linear-friendly vivid dark navy -> cobalt -> emerald -> white)
    bg_outer_top = (7.0, 16.0, 36.0)
    bg_outer_bot = (13.0, 30.0, 74.0)
    bg_card_top = (11.0, 27.0, 66.0)
    bg_card_bot = (28.0, 76.0, 198.0)

    white = (248.0, 251.0, 255.0)
    white_edge = (224.0, 236.0, 252.0)
    emerald_top = (16.0, 196.0, 138.0)
    emerald_bot = (5.0, 132.0, 96.0)
    slash_coral = (244.0, 63.0, 94.0)

    # Precompute raw scanline rows with PNG filter byte 0 per row
    stride = 1 + SIZE * 3
    raw = bytearray(stride * SIZE)

    for y in range(SIZE):
        row_offset = y * stride
        raw[row_offset] = 0  # PNG filter type None
        dy = y - CENTER
        y_norm = y / (SIZE - 1)

        # Row base outer & inner card background gradients
        outer_r, outer_g, outer_b = mix_rgb(bg_outer_top, bg_outer_bot, y_norm)
        card_r, card_g, card_b = mix_rgb(bg_card_top, bg_card_bot, y_norm)

        # Fast check whether scanline intersects shield bounding box
        in_shield_y = -360.0 <= dy <= 375.0
        in_symbol_y = -210.0 <= dy <= 190.0

        for x in range(SIZE):
            dx = x - CENTER
            x_norm = x / (SIZE - 1)

            # Subtle diagonal richness + rounded inner card frame
            diag_t = clamp(0.65 * y_norm + 0.35 * x_norm)
            r = mix(card_r, bg_card_bot[0], 0.25 * diag_t)
            g = mix(card_g, bg_card_bot[1], 0.25 * diag_t)
            b = mix(card_b, bg_card_bot[2], 0.25 * diag_t)

            # Soft radial cobalt/emerald aura behind shield
            dist_aura2 = dx * dx + (dy + 16.0) * (dy + 16.0)
            if dist_aura2 < 190000.0:
                aura = math.exp(-dist_aura2 / 68000.0)
                r += aura * 14.0
                g += aura * 44.0
                b += aura * 62.0

            # Outer subtle rounded-icon bezel rim (keeps 100% opaque RGB for iOS actool)
            d_box = sd_rounded_box(dx, dy, 468.0, 468.0, 178.0)
            if d_box > -4.0:
                # Subtle rim highlight along rounded edge + deep navy outside frame
                rim = math.exp(-abs(d_box) * 0.28) * 0.32
                t_out = smoothstep(-1.5, 1.5, d_box)
                r = mix(r + rim * 90.0, outer_r, t_out)
                g = mix(g + rim * 150.0, outer_g, t_out)
                b = mix(b + rim * 240.0, outer_b, t_out)

            if in_shield_y and -300.0 <= dx <= 300.0:
                d_base = sd_shield_base(dx, dy)
                d_outer = d_base - 24.0   # Rounded outer white shield boundary
                d_inner = d_base + 14.0   # Inner emerald shield boundary (38px crisp frame)

                # Soft shadow outside white shield
                if 0.0 < d_outer < 46.0:
                    shadow = (1.0 - smoothstep(0.0, 46.0, d_outer)) * 0.42
                    r *= 1.0 - shadow
                    g *= 1.0 - shadow
                    b *= 1.0 - shadow

                # White outer shield body
                if d_outer < 1.2:
                    t_shield = 1.0 - smoothstep(-1.0, 1.0, d_outer)
                    # Subtle cool sheen on white shield
                    sheen = clamp((dy + 320.0) / 680.0)
                    sr, sg, sb = mix_rgb(white, white_edge, sheen * 0.45)

                    # Inner emerald shield
                    if d_inner < 1.2:
                        t_inner = 1.0 - smoothstep(-1.0, 1.0, d_inner)
                        em_t = clamp((dy + 260.0) / 540.0)
                        er, eg, eb = mix_rgb(emerald_top, emerald_bot, em_t)

                        # Subtle inner bevel glow near inner shield rim
                        if d_inner > -12.0:
                            bevel = smoothstep(-12.0, -1.0, d_inner) * 0.25
                            er = mix(er, 4.0, bevel)
                            eg = mix(eg, 95.0, bevel)
                            eb = mix(eb, 70.0, bevel)

                        # Blocked-call symbol inside emerald shield
                        if in_symbol_y and -200.0 <= dx <= 200.0:
                            d_phone = sd_phone_handset(dx, dy)
                            # Diagonal block slash from bottom-left to top-right
                            d_slash = sd_segment(dx, dy, -124.0, 114.0, 124.0, -134.0) - 16.5

                            # Cutout gap around slash so it cleanly breaks the handset
                            if d_phone < 1.2 and d_slash > 11.0:
                                t_phone = 1.0 - smoothstep(-1.0, 1.0, d_phone)
                                if d_slash < 14.0:
                                    t_phone *= smoothstep(11.0, 14.0, d_slash)
                                er = mix(er, 255.0, t_phone)
                                eg = mix(eg, 255.0, t_phone)
                                eb = mix(eb, 255.0, t_phone)

                            # Bold coral-red slash bar
                            if d_slash < 1.2:
                                t_slash = 1.0 - smoothstep(-1.0, 1.0, d_slash)
                                sc_r, sc_g, sc_b = mix_rgb((255.0, 92.0, 118.0), slash_coral, clamp((dy + 140.0) / 260.0))
                                er = mix(er, sc_r, t_slash)
                                eg = mix(eg, sc_g, t_slash)
                                eb = mix(eb, sc_b, t_slash)

                        sr = mix(sr, er, t_inner)
                        sg = mix(sg, eg, t_inner)
                        sb = mix(sb, eb, t_inner)

                    r = mix(r, sr, t_shield)
                    g = mix(g, sg, t_shield)
                    b = mix(b, sb, t_shield)

            idx = row_offset + 1 + x * 3
            raw[idx] = int(clamp(r, 0.0, 255.0) + 0.5)
            raw[idx + 1] = int(clamp(g, 0.0, 255.0) + 0.5)
            raw[idx + 2] = int(clamp(b, 0.0, 255.0) + 0.5)

    # Encode PNG (signature + IHDR + IDAT + IEND)
    def png_chunk(chunk_type: bytes, data: bytes) -> bytes:
        chunk = chunk_type + data
        return struct.pack(">I", len(data)) + chunk + struct.pack(">I", zlib.crc32(chunk) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)  # 8-bit RGB opaque
    compressed = zlib.compress(bytes(raw), level=6)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", ihdr)
        + png_chunk(b"IDAT", compressed)
        + png_chunk(b"IEND", b"")
    )
    output_path.write_bytes(png_bytes)


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    out = repo_root / "Resources" / "Assets.xcassets" / "AppIcon.appiconset" / "AppIcon-1024.png"
    generate_icon(out)
    print(f"Generated {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
