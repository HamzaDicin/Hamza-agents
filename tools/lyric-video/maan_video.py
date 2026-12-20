#!/usr/bin/env python3
"""Lyric video for "Maan" (zouk) — vertical 1080x1920, drawn entirely in code.

Story told by the scenery: a bus leaves Diré Daoua at golden hour, crosses the
desert through sunset and night, reaches the lights of Djibouti, and arrives at
Cité Nassib at dawn. Lyrics are karaoke-synced from Suno's word alignment.

Usage:
  python3 maan_video.py --preview 10 30 60      # PNG stills at those seconds
  python3 maan_video.py                         # full MP4 render
"""
import argparse, json, math, os, random, subprocess, sys
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SONG_DIR = os.path.join(ROOT, "chansons", "2026-12-20-maan", "video")
FONTS = os.path.join(HERE, "fonts")
W, H, FPS = 1080, 1920, 30
DUR = 226.8
NFRAMES = int(math.ceil(DUR * FPS))
HZ = 1000                     # horizon line
ROAD_TOP, ROAD_BOT = 1062, 1132
TEXT_Y0 = 1160                # lyrics layer top
SS = 2                        # supersampling for sprites

# ----------------------------------------------------------------- helpers
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x

def smooth(x):
    x = clamp(x); return x * x * (3 - 2 * x)

def kf(t, keys):
    """Piecewise-smooth interpolation of scalars or tuples over (time, value)."""
    if t <= keys[0][0]: return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t <= t1:
            s = smooth((t - t0) / (t1 - t0)) if t1 > t0 else 1
            if isinstance(v0, tuple):
                return tuple(a + (b - a) * s for a, b in zip(v0, v1))
            return v0 + (v1 - v0) * s
    return keys[-1][1]

def window(t, a, b, fin=0.6, fout=0.6):
    return smooth((t - a) / fin) * (1 - smooth((t - (b - fout)) / fout))

def font(name, size, var=None):
    f = ImageFont.truetype(os.path.join(FONTS, name), size)
    if var:
        try: f.set_variation_by_name(var)
        except Exception: pass
    return f

def heart_poly(cx, cy, s, rot=0.0):
    pts = []
    for i in range(40):
        a = 2 * math.pi * i / 40
        x = 16 * math.sin(a) ** 3
        y = -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))
        xr = x * math.cos(rot) - y * math.sin(rot); yr = x * math.sin(rot) + y * math.cos(rot)
        pts.append((cx + xr * s / 16, cy + yr * s / 16))
    return pts

# ----------------------------------------------------------------- timeline
SKY = [  # (time, top colour, horizon colour)
    (0, (46, 70, 140), (255, 176, 96)), (22, (52, 62, 130), (255, 150, 84)),
    (44, (44, 38, 98), (236, 104, 88)), (56, (16, 16, 48), (96, 52, 104)),
    (72, (7, 9, 28), (34, 28, 66)), (108, (8, 10, 32), (58, 32, 84)),
    (132, (22, 12, 44), (86, 42, 104)), (156, (26, 22, 62), (150, 78, 112)),
    (186, (62, 72, 142), (255, 148, 110)), (206, (92, 126, 196), (255, 196, 136)),
    (227, (100, 140, 205), (255, 210, 150))]
NIGHT = [(0, 0), (40, 0.15), (56, 0.8), (70, 1), (150, 1), (186, 0.45), (206, 0.0)]
STARS = [(0, 0), (46, 0), (62, 1), (150, 1), (188, 0)]
DESERT = [(0, 1), (76, 1), (90, 0)]
CITY = [(0, 0), (78, 0), (92, 1), (150, 1), (164, 0)]
NASSIB = [(0, 0), (150, 0), (166, 1)]
BRIDGE = [(0, 0), (131, 0), (134.5, 1), (150, 1), (156, 0)]
SPEED = [(0, 0), (2, 0), (8, 230), (130, 230), (134, 150), (155, 150), (162, 230), (192, 230), (206, 0)]
ROUTE = [(0, 0), (22, 0.02), (78, 0.55), (92, 0.62), (150, 0.76), (204, 1.0)]
CHORUS_WINDOWS = [(55.4, 75.5), (111.2, 131.0), (155.8, 187.0)]

# road scroll = integral of speed
_scroll = np.zeros(NFRAMES + 1)
for i in range(1, NFRAMES + 1):
    _scroll[i] = _scroll[i - 1] + kf(i / FPS, SPEED) / FPS

# ----------------------------------------------------------------- layers (built once)
rng = np.random.default_rng(7)
TILE = 2 * W

def ridge(height, base, harmonics, seed):
    r = np.random.default_rng(seed)
    x = np.arange(TILE) / TILE * 2 * np.pi
    y = np.full(TILE, base, float)
    for n, amp in harmonics:
        y += amp * np.sin(n * x + r.uniform(0, 6.28))
    return np.clip(y, 0, height)

def mask_from_profile(prof, h):
    rows = np.arange(h)[:, None]
    return (rows >= (h - prof)[None, :]).astype(np.float32)

def tiled(m):
    return np.concatenate([m, m], axis=1)

def draw_mask(h, fn):
    im = Image.new("L", (TILE * SS, h * SS), 0)
    fn(ImageDraw.Draw(im))
    return np.asarray(im.resize((TILE, h), Image.LANCZOS), np.float32) / 255

FAR_H, NEAR_H = 300, 190
far_m = mask_from_profile(ridge(FAR_H, 150, [(3, 55), (7, 30), (13, 14), (29, 6)], 1), FAR_H)

def near_draw(d):
    prof = ridge(NEAR_H, 60, [(4, 26), (9, 14), (21, 7), (47, 3)], 2)
    pts = [(x * SS, (NEAR_H - prof[x]) * SS) for x in range(0, TILE, 2)]
    d.polygon(pts + [(TILE * SS, NEAR_H * SS), (0, NEAR_H * SS)], fill=255)
    r = random.Random(3)
    for _ in range(9):  # acacia trees, flat tops
        x = r.uniform(40, TILE - 40); g = NEAR_H - prof[int(x)] + 4
        th = r.uniform(40, 70); cw = r.uniform(50, 85)
        d.line([(x * SS, g * SS), (x * SS, (g - th) * SS)], fill=255, width=4 * SS)
        d.line([(x * SS, (g - th * 0.5) * SS), ((x + cw * 0.3) * SS, (g - th) * SS)], fill=255, width=3 * SS)
        d.ellipse([(x - cw / 2) * SS, (g - th - 14) * SS, (x + cw / 2) * SS, (g - th + 6) * SS], fill=255)
near_m = draw_mask(NEAR_H, near_draw)

CITY_H = 420
def city_draw(d, windows=False):
    r = random.Random(11); x = 0
    while x < TILE - 40:
        bw = r.uniform(50, 120); bh = r.uniform(70, 250)
        kind = r.random()
        if not windows:
            d.rectangle([x * SS, (CITY_H - bh) * SS, (x + bw) * SS, CITY_H * SS], fill=255)
            if kind < 0.12:  # minaret
                mx = x + bw / 2
                d.rectangle([(mx - 7) * SS, (CITY_H - bh - 90) * SS, (mx + 7) * SS, (CITY_H - bh) * SS], fill=255)
                d.polygon([((mx - 9) * SS, (CITY_H - bh - 90) * SS), ((mx + 9) * SS, (CITY_H - bh - 90) * SS), (mx * SS, (CITY_H - bh - 118) * SS)], fill=255)
            if kind > 0.9:   # palm
                px = x + bw + 10
                d.line([(px * SS, CITY_H * SS), ((px + 8) * SS, (CITY_H - 120) * SS)], fill=255, width=5 * SS)
                for a in range(0, 360, 45):
                    ex = px + 8 + 45 * math.cos(math.radians(a)); ey = CITY_H - 120 + 22 * math.sin(math.radians(a)) + 12
                    d.line([((px + 8) * SS, (CITY_H - 120) * SS), (ex * SS, ey * SS)], fill=255, width=4 * SS)
        else:
            for wy in np.arange(CITY_H - bh + 14, CITY_H - 12, 22):
                for wx in np.arange(x + 9, x + bw - 12, 18):
                    if r.random() < 0.45:
                        d.rectangle([wx * SS, wy * SS, (wx + 8) * SS, (wy + 10) * SS], fill=255)
        x += bw + r.uniform(4, 30)
    if not windows:  # port cranes
        for cx in (520, 1500):
            d.polygon([(cx * SS, CITY_H * SS), ((cx + 20) * SS, CITY_H * SS), ((cx + 14) * SS, (CITY_H - 360) * SS), ((cx + 6) * SS, (CITY_H - 360) * SS)], fill=255)
            d.rectangle([(cx - 120) * SS, (CITY_H - 360) * SS, (cx + 160) * SS, (CITY_H - 346) * SS], fill=255)
            d.line([((cx + 10) * SS, (CITY_H - 400) * SS), ((cx - 110) * SS, (CITY_H - 350) * SS)], fill=255, width=3 * SS)
            d.line([((cx + 10) * SS, (CITY_H - 400) * SS), ((cx + 150) * SS, (CITY_H - 350) * SS)], fill=255, width=3 * SS)
            d.rectangle([(cx + 6) * SS, (CITY_H - 400) * SS, (cx + 14) * SS, (CITY_H - 360) * SS], fill=255)
city_m = draw_mask(CITY_H, city_draw)
city_w = draw_mask(CITY_H, lambda d: city_draw(d, True))

HOUSE_H = 200
def house_draw(d, windows=False):
    r = random.Random(21); x = 0
    while x < TILE - 30:
        bw = r.uniform(70, 130); bh = r.uniform(55, 110)
        top = HOUSE_H - bh
        if not windows:
            d.rectangle([x * SS, top * SS, (x + bw) * SS, HOUSE_H * SS], fill=255)
            if r.random() < 0.5:  # roof terrace parapet / water tank
                d.rectangle([(x + bw * 0.6) * SS, (top - 22) * SS, (x + bw * 0.85) * SS, top * SS], fill=255)
            if r.random() < 0.3:  # small tree
                tx = x + bw + 12
                d.line([(tx * SS, HOUSE_H * SS), (tx * SS, (HOUSE_H - 70) * SS)], fill=255, width=4 * SS)
                d.ellipse([(tx - 26) * SS, (HOUSE_H - 110) * SS, (tx + 26) * SS, (HOUSE_H - 62) * SS], fill=255)
        else:
            for wx in np.arange(x + 14, x + bw - 20, 34):
                if r.random() < 0.7:
                    d.rectangle([wx * SS, (top + 18) * SS, (wx + 14) * SS, (top + 34) * SS], fill=255)
            d.rectangle([(x + bw / 2 - 9) * SS, (HOUSE_H - 34) * SS, (x + bw / 2 + 9) * SS, HOUSE_H * SS], fill=180)
        x += bw + r.uniform(16, 50)
house_m = draw_mask(HOUSE_H, house_draw)
house_w = draw_mask(HOUSE_H, lambda d: house_draw(d, True))

# stars (two twinkle phases)
def star_mask(seed, n):
    r = np.random.default_rng(seed)
    m = np.zeros((HZ, W), np.float32)
    ys = (r.random(n) ** 1.6 * (HZ - 220)).astype(int); xs = r.integers(0, W, n)
    br = r.uniform(0.3, 1.0, n)
    for y, x, b in zip(ys, xs, br):
        m[y, x] = b
        if b > 0.8:
            m[max(y - 1, 0):y + 2, max(x - 1, 0):x + 2] = np.maximum(m[max(y - 1, 0):y + 2, max(x - 1, 0):x + 2], b * 0.5)
    return m
STAR1, STAR2 = star_mask(5, 260), star_mask(6, 220)

def radial(r_out, core, power=2.2):
    yy, xx = np.mgrid[-r_out:r_out, -r_out:r_out]
    d = np.sqrt(xx ** 2 + yy ** 2)
    glow = np.clip(1 - d / r_out, 0, 1) ** power
    disk = np.clip(core + 1.5 - d, 0, 1)
    return glow.astype(np.float32), disk.astype(np.float32)
SUN_GLOW, SUN_DISK = radial(340, 70)
MOON_GLOW, MOON_DISK = radial(160, 46, 3.0)
yy, xx = np.mgrid[-160:160, -160:160]
MOON_DISK = MOON_DISK * (1 - np.clip(46 + 1.5 - np.sqrt((xx - 22) ** 2 + (yy + 10) ** 2), 0, 1))  # crescent

yy, xx = np.mgrid[0:H, 0:W]
VIGNETTE = (1 - 0.55 * np.clip(np.sqrt(((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H * 0.42) / (H * 0.62)) ** 2), 0, 1) ** 2.4).astype(np.float32)
del yy, xx

# ----------------------------------------------------------------- the bus
BW, BH = 470, 214
WHEELS = [(102, 176), (372, 176)]
COUPLE_WIN = 2

def make_bus(night):
    s = SS; im = Image.new("RGBA", (BW * s, BH * s), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    S = lambda *v: [c * s for c in v]
    # roof rack + luggage
    d.rectangle(S(70, 22, 390, 28), fill=(70, 66, 70, 255))
    for (x0, x1, y0, col) in [(84, 150, 2, (176, 116, 66)), (158, 232, 8, (88, 112, 146)), (240, 300, 0, (150, 62, 60)), (306, 372, 10, (190, 160, 90))]:
        d.rounded_rectangle(S(x0, y0, x1, 24), radius=4 * s, fill=col + (255,))
        d.line(S(x0 + 8, y0, x0 + 8, 24), fill=(60, 50, 40, 255), width=2 * s)
    # body
    d.rounded_rectangle(S(12, 28, 456, 178), radius=20 * s, fill=(240, 234, 220, 255))
    d.rectangle(S(12, 108, 456, 118), fill=(106, 178, 228, 255))   # light blue
    d.rectangle(S(12, 118, 456, 136), fill=(18, 148, 82, 255))     # green
    # red star
    cx, cy, R = 64, 156, 11
    pts = [(cx + (R if i % 2 == 0 else R * 0.42) * math.sin(math.pi * i / 5), cy - (R if i % 2 == 0 else R * 0.42) * math.cos(math.pi * i / 5)) for i in range(10)]
    d.polygon([(x * s, y * s) for x, y in pts], fill=(214, 40, 48, 255))
    # windows
    wcol = (255, 206, 120, 255) if night else (110, 150, 182, 255)
    for i in range(6):
        x = 34 + i * 58
        d.rounded_rectangle(S(x, 44, x + 50, 98), radius=6 * s, fill=wcol)
        if not night:
            d.polygon(S(x + 8, 98, x + 22, 44, x + 30, 44, x + 16, 98), fill=(170, 200, 220, 255))
    # passengers: one in window 0 and 4, the couple in COUPLE_WIN
    sil = (34, 28, 44, 255)
    def person(px, py, r=9):
        d.ellipse(S(px - r, py - r, px + r, py + r), fill=sil)
        d.rounded_rectangle(S(px - r - 6, py + r - 2, px + r + 6, py + 40), radius=8 * s, fill=sil)
    person(34 + 25, 72); person(34 + 4 * 58 + 22, 74)
    x = 34 + COUPLE_WIN * 58
    person(x + 16, 70); person(x + 35, 72, 8)
    # windshield + door
    d.polygon(S(396, 44, 440, 44, 452, 100, 396, 100), fill=wcol)
    d.rounded_rectangle(S(398, 106, 432, 172), radius=4 * s, outline=(120, 120, 130, 255), width=2 * s)
    # lights
    d.rounded_rectangle(S(446, 142, 458, 156), radius=3 * s, fill=(255, 240, 180, 255))
    d.rounded_rectangle(S(10, 138, 18, 160), radius=3 * s, fill=(220, 40, 40, 255))
    # wheel arches
    for wx, wy in WHEELS:
        d.ellipse(S(wx - 34, wy - 34, wx + 34, wy + 34), fill=(30, 28, 34, 255))
    d.rectangle(S(0, 178, BW, BH), fill=(0, 0, 0, 0))
    return im.resize((BW, BH), Image.LANCZOS)

BUS_DAY, BUS_NIGHT = make_bus(False), make_bus(True)
BUS_X, BUS_Y = 300, ROAD_TOP + 34 - 176 - 28

def make_beam():
    bw, bh = 420, 160
    a = np.zeros((bh, bw), np.float32)
    for x in range(bw):
        half = 10 + x * 0.28
        y0 = int(bh / 2 - half); y1 = int(bh / 2 + half * 0.6)
        a[max(y0, 0):min(y1, bh), x] = (1 - x / bw) ** 1.4
    a = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(8)), np.float32) / 255
    rgba = np.zeros((bh, bw, 4), np.uint8); rgba[..., 0] = 255; rgba[..., 1] = 236; rgba[..., 2] = 170
    rgba[..., 3] = (a * 120).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")
BEAM = make_beam()

# ----------------------------------------------------------------- lyrics
KEYWORDS = {"maan", "diré", "daoua", "cité", "nassib", "djibouti", "âme", "toi", "voyage", "visage", "demain"}
GOLD = (255, 204, 110)

def load_lines():
    data = json.load(open(os.path.join(SONG_DIR, "alignment.json")))
    text, cs, ce = [], [], []
    for tok, a, b in data["tokens"]:
        L = len(tok)
        for k, ch in enumerate(tok):
            text.append(ch); cs.append(a + (b - a) * k / L); ce.append(a + (b - a) * (k + 1) / L)
    text = "".join(text).replace("Mâne", "Maan")
    lines, start = [], 0
    for i in range(len(text) + 1):
        if i == len(text) or text[i] == "\n":
            seg = text[start:i]
            if seg.strip() and not seg.strip().startswith("("):
                off = start + (len(seg) - len(seg.lstrip()))
                words, j = [], off
                for w in seg.strip().split(" "):
                    if w:
                        idx = [k for k in range(j, j + len(w)) if text[k].isalnum()] or [j]
                        ws, we = cs[idx[0]], ce[idx[-1]]
                        words.append({"w": w, "s": ws, "e": min(we, ws + 1.4)})
                    j += len(w) + 1
                lines.append({"text": seg.strip(), "words": words, "s": words[0]["s"], "e": max(x["e"] for x in words)})
            start = i + 1
    return lines

LINES = load_lines()

def line_style(ln):
    t = ln["s"]
    if ln["text"].startswith("Maan, ô Maan"): return "name"
    if any(a <= t <= b for a, b in CHORUS_WINDOWS) or 133 <= t <= 145: return "chorus"
    return "verse"

STYLE_FONTS = {}
def sfont(style):
    if style not in STYLE_FONTS:
        STYLE_FONTS[style] = {
            "name": lambda: font("GreatVibes-Regular.ttf", 132),
            "chorus": lambda: font("PlayfairDisplay-Italic.ttf", 58, "Medium Italic"),
            "verse": lambda: font("PlayfairDisplay.ttf", 55, "Regular"),
        }[style]()
    return STYLE_FONTS[style]

LAYOUT = {}
def layout(i):
    if i in LAYOUT: return LAYOUT[i]
    ln = LINES[i]; style = line_style(ln); f = sfont(style)
    sp = f.getlength(" "); maxw = 990
    ws = [(wd, f.getlength(wd["w"])) for wd in ln["words"]]
    rw = lambda seg: sum(l for _, l in seg) + sp * (len(seg) - 1)
    if rw(ws) <= maxw:
        rows = [(ws, rw(ws))]
    else:  # balanced two-row split (no orphan words)
        k = min(range(1, len(ws)), key=lambda k: max(rw(ws[:k]), rw(ws[k:])))
        rows = [(ws[:k], rw(ws[:k])), (ws[k:], rw(ws[k:]))]
    lh = int(f.size * (1.05 if style == "name" else 1.3))
    placed = []
    for r, (row, rw) in enumerate(rows):
        x = (W - rw) / 2
        for wd, wl in row:
            placed.append((wd, x, r * lh)); x += wl + sp
    LAYOUT[i] = (style, f, placed, lh * len(rows))
    return LAYOUT[i]

def draw_line(d, gd, i, t, cy, alpha, t_enter):
    style, f, placed, bh = layout(i)
    y0 = cy - bh / 2
    for k, (wd, x, ry) in enumerate(placed):
        ent = smooth((t - t_enter - 0.045 * k) / 0.3)
        if ent <= 0: continue
        key = wd["w"].strip(",.!?…").lower() in KEYWORDS or style == "name" and wd["w"].startswith("Maan")
        active = wd["s"] - 0.05 <= t < wd["e"] + 0.15
        sung = t >= wd["s"]
        if not sung:
            col, a = (255, 255, 255), 0.34
        elif active:
            col, a = GOLD, 1.0
        else:
            col, a = (GOLD if key else (255, 248, 238)), 1.0
        dy = (1 - ent) * 22 - (7 if active else 0)
        A = int(255 * a * ent * alpha)
        pos = (x, y0 + ry + dy)
        d.text((pos[0] + 2, pos[1] + 3), wd["w"], font=f, fill=(0, 0, 0, int(A * 0.55)))
        d.text(pos, wd["w"], font=f, fill=col + (A,))
        if (active or (key and sung)) and alpha > 0.5:
            gd.text(pos, wd["w"], font=f, fill=int((200 if active else 90) * ent * alpha))

def lyrics_state(t):
    """Return list of (line index, centre y, alpha, enter time) to draw."""
    out = []
    C = 300  # centre inside text layer
    cur = None
    for i, ln in enumerate(LINES):
        if t >= ln["s"] - 0.35: cur = i
    if cur is None: return out
    ln = LINES[cur]
    nxt = LINES[cur + 1]["s"] if cur + 1 < len(LINES) else DUR
    gap_after = nxt - ln["e"]
    fade = 1.0
    if gap_after > 3.0:
        fade = 1 - smooth((t - (ln["e"] + 1.6)) / 0.8)
    if fade <= 0: return out
    T = ln["s"] - 0.35
    mv = smooth((t - T) / 0.45)
    _, _, _, bh = layout(cur)
    out.append((cur, C + 40 * (1 - mv), fade, T))
    if cur > 0:
        p = LINES[cur - 1]
        if ln["s"] - p["e"] < 3.0:
            _, _, _, pbh = layout(cur - 1)
            target = C - (bh / 2 + pbh / 2 + 34)
            out.append((cur - 1, C + (target - C) * mv, (1 - 0.68 * mv) * fade, -99))
    return out

# ----------------------------------------------------------------- frame
F_ROUTE = None
def fonts_misc():
    global F_ROUTE, F_ROUTE_S, F_TITLE, F_SUB, F_SMALL, F_END
    if F_ROUTE is None:
        F_ROUTE = font("Montserrat.ttf", 30, "SemiBold"); F_ROUTE_S = font("Montserrat.ttf", 24, "Medium")
        F_TITLE = font("GreatVibes-Regular.ttf", 300); F_SUB = font("PlayfairDisplay-Italic.ttf", 50, "Italic")
        F_SMALL = font("Montserrat.ttf", 30, "Light"); F_END = font("GreatVibes-Regular.ttf", 210)

def comp(frame, y0, mask_strip, off, col, a):
    if a <= 0.003: return
    h = mask_strip.shape[0]; o = int(off) % TILE
    m = np.concatenate([mask_strip, mask_strip[:, :W]], axis=1)[:, o:o + W] if o + W > TILE else mask_strip[:, o:o + W]
    m = m[..., None] * a
    reg = frame[y0:y0 + h]
    reg *= (1 - m); reg += m * np.array(col, np.float32)

def add_sprite(frame, glow, cx, cy, col, a):
    if a <= 0.003: return
    r = glow.shape[0] // 2
    x0, y0 = int(cx - r), int(cy - r); x1, y1 = x0 + 2 * r, y0 + 2 * r
    sx0, sy0 = max(0, -x0), max(0, -y0)
    X0, Y0, X1, Y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, HZ)
    if X1 <= X0 or Y1 <= Y0: return
    g = glow[sy0:sy0 + Y1 - Y0, sx0:sx0 + X1 - X0][..., None]
    frame[Y0:Y1, X0:X1] += g * np.array(col, np.float32) * a

def render(idx):
    fonts_misc()
    t = idx / FPS
    scroll = _scroll[idx]
    night = kf(t, NIGHT)
    top = kf(t, [(s[0], s[1]) for s in SKY]); bot = kf(t, [(s[0], s[2]) for s in SKY])
    frame = np.empty((H, W, 3), np.float32)
    s = (np.arange(HZ) / HZ) ** 1.6
    grad = np.array(top)[None, :] * (1 - s[:, None]) + np.array(bot)[None, :] * s[:, None]
    frame[:HZ] = grad[:, None, :]
    # stars
    sa = kf(t, STARS)
    if sa > 0:
        tw = STAR1 * (0.65 + 0.35 * math.sin(t * 1.3)) + STAR2 * (0.65 + 0.35 * math.cos(t * 1.7 + 1))
        frame[:HZ] += (tw * 255 * sa)[..., None]
    # sun (sets, then rises on the right at dawn)
    sun_set_y = kf(t, [(0, 640), (56, 1060)])
    if t < 60:
        add_sprite(frame, SUN_GLOW, 250, sun_set_y, (255, 170, 90), 0.75)
        add_sprite(frame, SUN_DISK, 250, sun_set_y, (255, 236, 190), 0.95)
    if t > 175:
        ry = kf(t, [(175, 1080), (226, 760)])
        add_sprite(frame, SUN_GLOW, 860, ry, (255, 160, 100), 0.8 * smooth((t - 175) / 10))
        add_sprite(frame, SUN_DISK, 860, ry, (255, 230, 180), 1.0)
    ma = window(t, 58, 182, 6, 10)
    if ma > 0:
        my = kf(t, [(58, 330), (182, 230)])
        add_sprite(frame, MOON_GLOW, 820, my, (180, 190, 255), 0.35 * ma)
        add_sprite(frame, MOON_DISK, 820, my, (245, 240, 225), ma)
    # silhouettes
    day_far = (176, 112, 98); ngt_far = (44, 36, 78)
    day_near = (120, 74, 62); ngt_near = (24, 20, 44)
    mix = lambda a, b, k: tuple(x + (y - x) * k for x, y in zip(a, b))
    da = kf(t, DESERT)
    comp(frame, HZ - FAR_H, far_m, scroll * 0.12, mix(day_far, ngt_far, night), da)
    ca = kf(t, CITY)
    city_col = mix((150, 120, 130), (20, 18, 40), night)
    comp(frame, HZ - CITY_H, city_m, scroll * 0.2 + 300, city_col, ca)
    comp(frame, HZ - CITY_H, city_w, scroll * 0.2 + 300, (255, 196, 110), ca * night * 0.95)
    comp(frame, HZ - NEAR_H, near_m, scroll * 0.45, mix(day_near, ngt_near, night), da)
    na = kf(t, NASSIB)
    comp(frame, HZ - HOUSE_H, house_m, scroll * 0.45, mix((214, 180, 150), (40, 32, 58), night * 0.8), na)
    comp(frame, HZ - HOUSE_H, house_w, scroll * 0.45, (255, 200, 120), na * max(night, 0.25))
    # ground, road, lower area
    ground = mix((206, 150, 100), (40, 30, 52), night)
    frame[HZ:ROAD_TOP] = np.array(ground, np.float32)
    road = mix((70, 66, 72), (26, 24, 36), night)
    frame[ROAD_TOP:ROAD_BOT] = np.array(road, np.float32)
    frame[ROAD_TOP:ROAD_TOP + 3] = np.array(mix(road, (255, 255, 255), 0.25), np.float32)
    xs = (np.arange(W) + scroll) % 130 < 64
    frame[1094:1100, xs] = np.array(mix((240, 220, 160), (150, 140, 110), night), np.float32)
    k = np.linspace(0, 1, H - ROAD_BOT)[:, None] ** 0.6
    low_top = np.array(mix(ground, (0, 0, 0), 0.45), np.float32); low_bot = np.array((9, 7, 18), np.float32)
    frame[ROAD_BOT:] = (low_top * (1 - k) + low_bot * k)[:, None, :]
    # grade: bridge = warm memory tint; vignette always
    b = kf(t, BRIDGE)
    if b > 0:
        g = frame.mean(axis=2, keepdims=True)
        sep = np.concatenate([g * 1.08, g * 0.9, g * 0.72], axis=2)
        frame = frame * (1 - 0.5 * b) + sep * 0.5 * b
    frame *= (VIGNETTE * (1 - 0.25 * b) + 0.25 * b * VIGNETTE ** 2)[..., None]
    img = Image.fromarray(np.clip(frame, 0, 255).astype(np.uint8)).convert("RGBA")

    # bus
    stop = clamp(kf(t, SPEED) / 230)
    bob = 2.2 * math.sin(t * 2 * math.pi * 86 / 60) * (0.3 + 0.7 * stop)
    bus = Image.blend(BUS_DAY, BUS_NIGHT, clamp(night * 1.15))
    by = int(BUS_Y + bob)
    if night > 0.05:
        img.alpha_composite(beam_alpha(night), (BUS_X + 452, by + 70))
    img.alpha_composite(bus, (BUS_X, by))
    d = ImageDraw.Draw(img)
    ang = scroll / 26.0
    for wx, wy in WHEELS:
        cx, cy = BUS_X + wx, BUS_Y + wy
        d.ellipse([cx - 27, cy - 27, cx + 27, cy + 27], fill=(24, 24, 30, 255))
        d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], fill=(160, 160, 170, 255))
        for j in range(5):
            a = ang + j * 2 * math.pi / 5
            d.line([cx, cy, cx + 13 * math.cos(a), cy + 13 * math.sin(a)], fill=(90, 90, 100, 255), width=3)

    # particles overlay
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
    R = random.Random(99)
    if t < 80 and stop > 0.1:  # dust behind the bus
        dfac = (1 - smooth((t - 70) / 10)) * stop
        for k in range(46):
            ph = (t / 2.4 + k / 46) % 1
            jx, jy = R.uniform(-20, 20), R.uniform(0.3, 1)
            x = BUS_X + 10 - ph * 520 + jx; y = ROAD_TOP + 30 - ph * 70 * jy
            r = 3 + ph * 14
            od.ellipse([x - r, y - r, x + r, y + r], fill=(225, 196, 150, int(80 * (1 - ph) * dfac)))
    bk = window(t, 88, 154, 4, 6)
    if bk > 0:  # city light bokeh
        for k in range(26):
            x = (R.uniform(0, W + 200) - t * R.uniform(8, 25)) % (W + 200) - 100
            y = R.uniform(420, 960); r = R.uniform(16, 52)
            col = R.choice([(255, 196, 110), (255, 150, 120), (120, 200, 255), (255, 230, 170)])
            od.ellipse([x - r, y - r, x + r, y + r], fill=col + (int(34 * bk),))
    bm = kf(t, BRIDGE)
    if bm > 0:  # floating memory motes
        for k in range(60):
            x = (R.uniform(0, W) + 30 * math.sin(t * 0.4 + k)) % W
            y = (R.uniform(0, 1100) - t * R.uniform(6, 20)) % 1100
            r = R.uniform(2, 5)
            od.ellipse([x - r, y - r, x + r, y + r], fill=(255, 220, 150, int(150 * bm * (0.5 + 0.5 * math.sin(t * 2 + k)))))
    for a0, b0 in CHORUS_WINDOWS + [(186, 219.5)]:  # rising hearts
        if a0 - 1 <= t <= b0 + 7:
            n = int((b0 - a0) / 0.42)
            for k in range(n):
                birth = a0 + k * 0.42; age = t - birth
                if 0 <= age < 6.5:
                    rx = random.Random(k * 31 + int(a0)).uniform(60, W - 60)
                    sz = random.Random(k * 17 + int(a0)).uniform(12, 30)
                    x = rx + 26 * math.sin(age * 1.4 + k); y = 1060 - age * 150
                    al = smooth(age / 0.6) * (1 - smooth((age - 4.5) / 2))
                    col = (255, 96, 128) if k % 3 else (255, 200, 120)
                    od.polygon(heart_poly(x, y, sz, 0.25 * math.sin(age + k)), fill=col + (int(170 * al),))
    if 22 < t < 206:  # a small heart rises from the couple's window
        age = (t - 22) % 4.0
        hx = BUS_X + 34 + COUPLE_WIN * 58 + 26 + 8 * math.sin(age * 2); hy = by + 40 - age * 34
        al = smooth(age / 0.5) * (1 - smooth((age - 2.6) / 1.2))
        od.polygon(heart_poly(hx, hy, 11), fill=(255, 90, 120, int(230 * al)))
    if t > 203:  # arrival: big glowing heart over Cité Nassib
        hb = smooth((t - 203) / 3) * (1 - smooth((t - 219) / 1.5))
        pulse = 1 + 0.06 * math.sin(t * 2 * math.pi * 86 / 60)
        for rr, aa in ((95, 40), (80, 70), (66, 230)):
            od.polygon(heart_poly(300, 790, rr * pulse), fill=(255, 92, 124, int(aa * hb)))
    img.alpha_composite(ov)

    # route bar
    top_bar(img, t)
    # lyrics + cards
    tl = Image.new("RGBA", (W, H - TEXT_Y0), (0, 0, 0, 0)); td = ImageDraw.Draw(tl)
    gl = Image.new("L", (W, H - TEXT_Y0), 0); gd = ImageDraw.Draw(gl)
    for i, cy, al, te in lyrics_state(t):
        draw_line(td, gd, i, t, cy, al, te if te > -50 else -99)
    cards(td, gd, t)
    glow = gl.filter(ImageFilter.GaussianBlur(14))
    gold = Image.new("RGBA", tl.size, GOLD + (0,)); gold.putalpha(glow)
    img.alpha_composite(gold, (0, TEXT_Y0)); img.alpha_composite(tl, (0, TEXT_Y0))
    # final fade to black
    fo = smooth((t - 224.8) / 2.0)
    if fo > 0:
        img = Image.blend(img, Image.new("RGBA", img.size, (0, 0, 0, 255)), fo)
    fi = 1 - smooth(t / 1.2)
    if fi > 0:
        img = Image.blend(img, Image.new("RGBA", img.size, (0, 0, 0, 255)), fi)
    return img.convert("RGB")

_BEAMS = {}
def beam_alpha(night):
    q = round(night, 2)
    if q not in _BEAMS:
        a = np.asarray(BEAM).copy(); a[..., 3] = (a[..., 3] * q).astype(np.uint8)
        _BEAMS[q] = Image.fromarray(a, "RGBA")
    return _BEAMS[q]

def top_bar(img, t):
    a = window(t, 2.5, 222, 1.5, 2)
    if a <= 0: return
    ov = Image.new("RGBA", (W, 230), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    d.rounded_rectangle([40, 70, W - 40, 205], radius=36, fill=(10, 8, 22, int(120 * a)))
    x0, x1, y = 90, W - 90, 168
    p = kf(t, ROUTE)
    for x in range(x0, x1, 16):
        on = (x - x0) / (x1 - x0) <= p
        d.ellipse([x - 3, y - 3, x + 3, y + 3], fill=((255, 204, 110) if on else (255, 255, 255)) + (int((230 if on else 90) * a),))
    for frac, label, anchor in ((0, "DIRÉ DAOUA", "la"), (0.62, "DJIBOUTI", "ma"), (1, "CITÉ NASSIB", "ra")):
        x = x0 + frac * (x1 - x0)
        d.ellipse([x - 7, y - 7, x + 7, y + 7], fill=(255, 255, 255, int(230 * a)))
        fnt = F_ROUTE if frac in (0, 1) else F_ROUTE_S
        d.text((x, 96), label, font=fnt, anchor=anchor, fill=(255, 244, 226, int(235 * a)))
    bx = x0 + p * (x1 - x0)
    d.ellipse([bx - 18, y - 18, bx + 18, y + 18], fill=(255, 204, 110, int(80 * a)))
    d.polygon(heart_poly(bx, y + 1, 13), fill=(255, 92, 124, int(255 * a)))
    img.alpha_composite(ov, (0, 0))

def cards(d, gd, t):
    # intro title
    a = smooth((t - 1.5) / 2.5) * (1 - smooth((t - 19.6) / 1.6))
    if a > 0:
        for dd, fill in ((d, GOLD + (int(255 * a),)), (gd, int(160 * a))):
            dd.text((W / 2, 250), "Maan", font=F_TITLE, anchor="mm", fill=fill)
        s2 = smooth((t - 4.5) / 2) * (1 - smooth((t - 19.6) / 1.6))
        d.text((W / 2, 440), "de Diré Daoua à Cité Nassib", font=F_SUB, anchor="mm", fill=(255, 244, 230, int(235 * s2)))
        s3 = smooth((t - 7.5) / 2) * (1 - smooth((t - 19.6) / 1.6))
        d.text((W / 2, 530), "U N E   C H A N S O N   D E   H A M Z A", font=F_SMALL, anchor="mm", fill=(255, 255, 255, int(170 * s3)))
    # end card
    e = smooth((t - 219.8) / 1.6)
    if e > 0:
        for dd, fill in ((d, GOLD + (int(255 * e),)), (gd, int(170 * e))):
            dd.text((W / 2, 250), "Pour Maan", font=F_END, anchor="mm", fill=fill)
        pulse = 1 + 0.08 * math.sin(t * 2 * math.pi * 86 / 60)
        d.polygon(heart_poly(W / 2, 420, 40 * pulse), fill=(255, 92, 124, int(255 * e)))
        d.text((W / 2, 530), "— Hamza", font=F_SUB, anchor="mm", fill=(255, 244, 230, int(235 * e)))

# ----------------------------------------------------------------- output
def render_chunk(args):
    ci, a, b, out = args
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
                          "-crf", "21", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    for i in range(a, b):
        p.stdin.write(render(i).tobytes())
        if (i - a) % 300 == 0: print(f"chunk {ci}: {i - a}/{b - a}", flush=True)
    p.stdin.close(); p.wait()
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", nargs="*", type=float)
    ap.add_argument("--out", default=os.path.join(SONG_DIR, "Maan-lyric-video.mp4"))
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    args = ap.parse_args()
    if args.preview is not None:
        pdir = os.path.join(SONG_DIR, "preview"); os.makedirs(pdir, exist_ok=True)
        for s in args.preview:
            render(int(s * FPS)).save(os.path.join(pdir, f"t{s:06.1f}.png"))
        print("previews in", pdir); return
    tmp = os.path.join(SONG_DIR, "_chunks"); os.makedirs(tmp, exist_ok=True)
    n = args.workers; step = math.ceil(NFRAMES / n)
    jobs = [(c, c * step, min(NFRAMES, (c + 1) * step), os.path.join(tmp, f"c{c:02d}.mp4")) for c in range(n)]
    with Pool(n) as pool:
        outs = pool.map(render_chunk, jobs)
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join(f"file '{o}'\n" for o in outs))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                    "-i", os.path.join(SONG_DIR, "maan.mp3"), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-shortest", "-movflags", "+faststart", args.out], check=True)
    print("done:", args.out)

if __name__ == "__main__":
    main()
