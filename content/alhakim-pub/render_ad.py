#!/usr/bin/env python3
"""Al-Hakim Center — 9:16 French ad. Renders frames with PIL and pipes them to ffmpeg.
Usage: python3 render_ad.py <out_dir>   (needs flyer.png, voice.mp3, music.mp3 in out_dir)
"""
import math, os, subprocess, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

D = sys.argv[1] if len(sys.argv) > 1 else '.'
W, H, FPS = 1080, 1920, 30
DUR = 47.5
NAVY = (18, 28, 64); NAVY2 = (30, 45, 95); RED = (232, 39, 77); BLUE = (40, 110, 230)
WHITE = (255, 255, 255); PINK = (255, 120, 150); LIGHT = (205, 215, 240)
FD = '/usr/share/fonts/opentype/inter/'
_fc = {}
def F(w, s):
    k = (w, s)
    if k not in _fc: _fc[k] = ImageFont.truetype(FD + f'Inter-{w}.otf', s)
    return _fc[k]

# ---------- easing ----------
def clamp(x, a=0, b=1): return max(a, min(b, x))
def prog(t, t0, d=0.45): return clamp((t - t0) / d)
def ease_out(x): return 1 - (1 - x) ** 3
def back(x):
    c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2

# ---------- assets ----------
fly = Image.open(os.path.join(D, 'flyer.png')).convert('RGB')
bg_src = fly.crop((150, 300, 576, 760)).resize((int(1960 * 426 / 460), 1960), Image.LANCZOS)
bg_src = bg_src.filter(ImageFilter.GaussianBlur(18))
emblem = fly.crop((40, 186, 90, 246)).resize((150, 180), Image.LANCZOS)
em_mask = Image.new('L', emblem.size, 0)
ImageDraw.Draw(em_mask).ellipse((4, 18, 146, 176), fill=255)
ImageDraw.Draw(em_mask).polygon([(10, 40), (75, 0), (140, 40), (75, 70)], fill=255)

def background(t):
    s = 1.08 + 0.05 * math.sin(t / 9)
    img = bg_src.resize((int(bg_src.width * s), int(bg_src.height * s)), Image.BILINEAR)
    ox = int((img.width - W) / 2 + 25 * math.sin(t / 7)); oy = int((img.height - H) / 2)
    img = img.crop((ox, oy, ox + W, oy + H))
    ov = Image.new('RGB', (W, H), NAVY)
    img = Image.blend(img, ov, 0.78)
    d = ImageDraw.Draw(img, 'RGBA')
    # signature red/blue diagonal stripes from the flyer
    off = (t * 40) % 400
    for i, col in enumerate([RED, BLUE]):
        x = 1010 + i * 55
        d.polygon([(x, -20), (x + 40, -20), (x - 120, 250), (x - 160, 250)], fill=col + (235,))
    d.polygon([(-60, 1700), (-10, 1700), (-230, 2000), (-280, 2000)], fill=RED + (200,))
    return img

def text_c(d, y, s, font, fill=WHITE, alpha=255, x=None):
    w = d.textlength(s, font=font)
    d.text(((W - w) / 2 if x is None else x, y), s, font=font, fill=fill[:3] + (int(alpha),))

def pill(d, box, fill, r=None):
    x0, y0, x1, y1 = box; r = r or (y1 - y0) // 2
    d.rounded_rectangle(box, r, fill=fill)

def layer():
    return Image.new('RGBA', (W, H), (0, 0, 0, 0))

def paste_scaled(base, lay, sc, cx, cy, alpha=1.0):
    if sc <= 0.01 or alpha <= 0: return
    if abs(sc - 1) > 1e-3:
        lw, lh = int(W * sc), int(H * sc)
        lay = lay.resize((lw, lh), Image.BILINEAR)
        tmp = layer(); tmp.paste(lay, (int(cx - cx * sc), int(cy - cy * sc)))
        lay = tmp
    if alpha < 1:
        a = lay.split()[3].point(lambda v: int(v * alpha)); lay.putalpha(a)
    base.alpha_composite(lay)

def logo(d, base, cx, y, sc=1.0, a=255):
    em = emblem.resize((int(150 * sc), int(180 * sc)))
    m = em_mask.resize(em.size).point(lambda v: int(v * a / 255))
    tw = d.textlength('AL-HAKIM', font=F('Black', int(84 * sc)))
    total = em.width + 24 * sc + tw
    x = cx - total / 2
    base.paste(em, (int(x), int(y)), m)
    d.text((x + em.width + 24 * sc, y + 22 * sc), 'AL-HAKIM', font=F('Black', int(84 * sc)), fill=WHITE + (a,))
    sp = 'C  E  N  T  E  R'
    d.text((x + em.width + 28 * sc, y + 118 * sc), sp, font=F('Bold', int(36 * sc)), fill=PINK + (a,))

# ---------- icons ----------
def icon(d, kind, cx, cy, r, col=WHITE):
    lw = max(4, r // 9)
    if kind == 'people':
        d.ellipse((cx - r*.55 - r*.22, cy - r*.55, cx - r*.55 + r*.22, cy - r*.12), outline=col, width=lw)
        d.ellipse((cx + r*.55 - r*.22, cy - r*.55, cx + r*.55 + r*.22, cy - r*.12), outline=col, width=lw)
        d.ellipse((cx - r*.3, cy - r*.75, cx + r*.3, cy - r*.15), fill=col)
        d.chord((cx - r*.6, cy - r*.05, cx + r*.6, cy + r*1.0), 180, 360, fill=col)
    elif kind == 'screen':
        d.rounded_rectangle((cx - r*.8, cy - r*.6, cx + r*.8, cy + r*.4), r//8, outline=col, width=lw)
        d.rectangle((cx - r*.1, cy + r*.4, cx + r*.1, cy + r*.6), fill=col)
        d.rounded_rectangle((cx - r*.45, cy + r*.58, cx + r*.45, cy + r*.72), 4, fill=col)
    elif kind == 'target':
        for k in (0.8, 0.5):
            d.ellipse((cx - r*k, cy - r*k, cx + r*k, cy + r*k), outline=col, width=lw)
        d.ellipse((cx - r*.18, cy - r*.18, cx + r*.18, cy + r*.18), fill=col)
    elif kind == 'award':
        d.polygon([(cx - r*.35, cy + r*.1), (cx - r*.55, cy + r*.9), (cx - r*.2, cy + r*.7), (cx - r*.05, cy + r*.95), (cx, cy + r*.2)], fill=col)
        d.polygon([(cx + r*.35, cy + r*.1), (cx + r*.55, cy + r*.9), (cx + r*.2, cy + r*.7), (cx + r*.05, cy + r*.95), (cx, cy + r*.2)], fill=col)
        d.ellipse((cx - r*.55, cy - r*.75, cx + r*.55, cy + r*.35), fill=col)
        d.ellipse((cx - r*.32, cy - r*.52, cx + r*.32, cy + r*.12), outline=RED, width=lw)
    elif kind == 'bubble':
        d.rounded_rectangle((cx - r*.8, cy - r*.6, cx + r*.8, cy + r*.35), r//4, fill=col)
        d.polygon([(cx - r*.4, cy + r*.3), (cx - r*.5, cy + r*.75), (cx, cy + r*.3)], fill=col)
        f = F('Black', int(r * .55)); s = 'Aa'; w = d.textlength(s, font=f)
        d.text((cx - w/2, cy - r*.5), s, font=f, fill=NAVY)
    elif kind == 'chart':
        for i, hh in enumerate((0.5, 0.9, 1.3)):
            x = cx - r*.7 + i * r*.5
            d.rectangle((x, cy + r*.6 - hh*r*.9, x + r*.35, cy + r*.6), fill=col)
        d.line((cx - r*.8, cy + r*.68, cx + r*.8, cy + r*.68), fill=col, width=lw)
    elif kind == 'calc':
        d.rounded_rectangle((cx - r*.55, cy - r*.75, cx + r*.55, cy + r*.75), r//7, outline=col, width=lw)
        d.rectangle((cx - r*.35, cy - r*.55, cx + r*.35, cy - r*.25), fill=col)
        for i in range(3):
            for j in range(3):
                x = cx - r*.32 + i * r*.32; y = cy - r*.02 + j * r*.25
                d.ellipse((x - r*.08, y - r*.08, x + r*.08, y + r*.08), fill=col)
    elif kind == 'clock':
        d.ellipse((cx - r*.75, cy - r*.75, cx + r*.75, cy + r*.75), outline=col, width=lw)
        d.line((cx, cy, cx, cy - r*.45), fill=col, width=lw); d.line((cx, cy, cx + r*.35, cy), fill=col, width=lw)

def card(base, box, kind, title, sub, a, accent=RED):
    d = ImageDraw.Draw(base, 'RGBA')
    x0, y0, x1, y1 = box
    d.rounded_rectangle(box, 28, fill=(255, 255, 255, int(28 * a)), outline=(255, 255, 255, int(70 * a)), width=2)
    r = 58; cx = x0 + 40 + r; cy = (y0 + y1) / 2
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=accent + (int(255 * a),))
    icon(d, kind, cx, cy, int(r * .72), WHITE + (int(255 * a),))
    tx = cx + r + 34
    if sub:
        d.text((tx, cy - 52), title, font=F('ExtraBold', 50), fill=WHITE + (int(255 * a),))
        d.text((tx, cy + 6), sub, font=F('Medium', 38), fill=LIGHT + (int(255 * a),))
    else:
        d.text((tx, cy - 32), title, font=F('ExtraBold', 52), fill=WHITE + (int(255 * a),))

# ---------- scenes ----------
def scene_open(t, base):  # 0 - 6.4
    d = ImageDraw.Draw(base, 'RGBA')
    p = ease_out(prog(t, 0.0, 0.6)); logo(d, base, W/2, 330 - 60 * (1 - p), 1.0, int(255 * p))
    p = back(prog(t, 1.6, 0.4))
    if p > 0:
        lay = layer(); dl = ImageDraw.Draw(lay)
        s = 'ANNÉE 2026 – 2027'; f = F('Black', 50); w = dl.textlength(s, font=f)
        pill(dl, ((W - w)/2 - 40, 640, (W + w)/2 + 40, 730), RED, 14); dl.text(((W - w)/2, 652), s, font=f, fill=WHITE)
        paste_scaled(base, lay, p, W/2, 685)
    for i, (word, t0) in enumerate((('Inscriptions', 2.0), ('ouvertes !', 5.5))):
        p = prog(t, t0, 0.35)
        if p > 0:
            lay = layer(); dl = ImageDraw.Draw(lay)
            text_c(dl, 800 + i * 175, word, F('Black', 150))
            paste_scaled(base, lay, 1.6 - 0.6 * ease_out(p), W/2, 880 + i * 175, ease_out(p))
    p = ease_out(prog(t, 3.0, 0.6))
    if p > 0:
        text_c(d, 1230 + 30 * (1 - p), 'Formations professionnelles à Djibouti', F('SemiBold', 46), LIGHT, 255 * p)

def scene_slogan(t, base):  # 6.4 - 9.3
    d = ImageDraw.Draw(base, 'RGBA')
    p = ease_out(prog(t, 6.55, 0.4))
    text_c(d, 700 - 50 * (1 - p), 'Apprenez', F('Black', 140), WHITE, 255 * p)
    text_c(d, 860 - 50 * (1 - p), "aujourd'hui.", F('Black', 140), WHITE, 255 * p)
    p = ease_out(prog(t, 8.05, 0.4))
    text_c(d, 1060 + 50 * (1 - p), 'Allez plus loin', F('Black', 120), PINK, 255 * p)
    text_c(d, 1200 + 50 * (1 - p), 'demain.', F('Black', 120), PINK, 255 * p)

FIL = [('bubble', 'Langues', None, 9.4), ('screen', 'Informatique', '& technologie', 9.95),
       ('chart', 'Management', '& business', 12.25), ('calc', 'Comptabilité', '& finance', 14.2)]
def scene_filieres(t, base):  # 9.3 - 16.2
    d = ImageDraw.Draw(base, 'RGBA')
    text_c(d, 380, 'NOS FILIÈRES', F('Black', 64), PINK)
    for i, (k, a, b, t0) in enumerate(FIL):
        p = prog(t, t0, 0.45)
        if p <= 0: continue
        dx = (1 - ease_out(p)) * (W if i % 2 == 0 else -W) * 0.6
        lay = layer(); y = 520 + i * 270
        card(lay, (90, y, W - 90, y + 220), k, a, b, 1, RED if i % 2 == 0 else BLUE)
        base.alpha_composite(lay, (int(dx), 0)) if dx == 0 else base.alpha_composite(lay.transform(lay.size, Image.AFFINE, (1, 0, -dx, 0, 1, 0)))

def scene_numbers(t, base):  # 16.2 - 18.8
    d = ImageDraw.Draw(base, 'RGBA')
    p = prog(t, 16.3, 0.9); n = int(round(19 * ease_out(p)))
    if p > 0:
        text_c(d, 470, str(n), F('Black', 330), PINK)
        text_c(d, 840, 'formations', F('ExtraBold', 80), WHITE)
    p = prog(t, 17.65, 0.4)
    if p > 0:
        lay = layer(); dl = ImageDraw.Draw(lay)
        text_c(dl, 1010, '4', F('Black', 330), (120, 175, 255)); text_c(dl, 1380, 'filières', F('ExtraBold', 80), WHITE)
        paste_scaled(base, lay, back(p), W/2, 1250)

FEAT = [('people', 'Formateurs', 'expérimentés', 18.85), ('screen', '30 postes', 'informatiques', 20.9),
        ('target', 'Méthodes', 'pratiques', 22.55), ('award', 'Attestation', 'de formation', 23.75)]
def scene_features(t, base):  # 18.8 - 26.3
    d = ImageDraw.Draw(base, 'RGBA')
    text_c(d, 380, 'POURQUOI AL-HAKIM ?', F('Black', 64), PINK)
    for i, (k, a, b, t0) in enumerate(FEAT):
        p = prog(t, t0, 0.4)
        if p <= 0: continue
        lay = layer(); y = 520 + i * 270
        card(lay, (90, y, W - 90, y + 220), k, a, b, 1, BLUE if i % 2 == 0 else RED)
        paste_scaled(base, lay, 0.6 + 0.4 * back(p), W/2, y + 110, ease_out(p))

def scene_times(t, base):  # 26.3 - 29.1
    d = ImageDraw.Draw(base, 'RGBA')
    p = ease_out(prog(t, 26.35, 0.4))
    lay = layer(); dl = ImageDraw.Draw(lay); icon(dl, 'clock', W/2, 560, 130, WHITE)
    paste_scaled(base, lay, 1, W/2, 560, p)
    text_c(d, 760, 'Cours au choix', F('Black', 96), WHITE, 255 * p)
    for i, (s, t0) in enumerate((('Matin', 26.8), ('Après-midi', 27.5), ('Soir', 28.6))):
        q = prog(t, t0, 0.35)
        if q <= 0: continue
        lay = layer(); dl = ImageDraw.Draw(lay); f = F('Black', 80); w = dl.textlength(s, font=f); y = 960 + i * 200
        pill(dl, ((W - w)/2 - 70, y, (W + w)/2 + 70, y + 150), [RED, BLUE, (90, 60, 170)][i])
        dl.text(((W - w)/2, y + 28), s, font=f, fill=WHITE)
        paste_scaled(base, lay, back(q), W/2, y + 75)

def scene_urgent(t, base):  # 29.1 - 32.85
    d = ImageDraw.Draw(base, 'RGBA')
    p = prog(t, 29.15, 0.35)
    lay = layer(); dl = ImageDraw.Draw(lay)
    pulse = 1 + 0.04 * math.sin(t * 9)
    text_c(dl, 640, '⚠', F('Black', 10)) if False else None
    s = 'PLACES'; text_c(dl, 640, s, F('Black', 190), WHITE)
    text_c(dl, 850, 'LIMITÉES !', F('Black', 170), RED)
    paste_scaled(base, lay, (0.5 + 0.5 * back(p)) * pulse, W/2, 860, clamp(p * 2))
    q = prog(t, 31.5, 0.4)
    if q > 0:
        lay = layer(); dl = ImageDraw.Draw(lay); s = 'INSCRIVEZ-VOUS MAINTENANT'; f = F('Black', 48); w = dl.textlength(s, font=f)
        pill(dl, ((W - w)/2 - 60, 1180, (W + w)/2 + 60, 1320), WHITE)
        dl.text(((W - w)/2, 1222), s, font=f, fill=NAVY)
        paste_scaled(base, lay, back(q), W/2, 1250)

def scene_contact(t, base):  # 32.85 - 41.9
    d = ImageDraw.Draw(base, 'RGBA')
    p = ease_out(prog(t, 32.9, 0.4))
    text_c(d, 470, 'Appelez-nous', F('Black', 96), WHITE, 255 * p)
    groups = [('77', 33.65), ('70', 34.95), ('34', 35.9), ('36', 36.65)]
    f = F('Black', 165); gap = 34
    ws = [d.textlength(g, font=f) for g, _ in groups]; x = (W - sum(ws) - gap * 3) / 2
    for (g, t0), w in zip(groups, ws):
        q = prog(t, t0, 0.3)
        if q > 0:
            lay = layer(); dl = ImageDraw.Draw(lay); dl.text((x, 650), g, font=f, fill=PINK)
            paste_scaled(base, lay, back(q), x + w/2, 760, clamp(q * 2))
        x += w + gap
    q = ease_out(prog(t, 37.75, 0.4))
    if q > 0:
        text_c(d, 960, 'ou inscription en ligne', F('SemiBold', 56), LIGHT, 255 * q)
        lay = layer(); dl = ImageDraw.Draw(lay); s = 'alhakimcenter.com'; f2 = F('Black', 86); w = dl.textlength(s, font=f2)
        pill(dl, ((W - w)/2 - 50, 1080, (W + w)/2 + 50, 1230), BLUE)
        dl.text(((W - w)/2, 1110), s, font=f2, fill=WHITE)
        paste_scaled(base, lay, back(prog(t, 39.75, 0.4)), W/2, 1155)
    q = ease_out(prog(t, 39.75, 0.4))
    if q > 0: text_c(d, 1270, 'info.alhakimcenter@gmail.com', F('Medium', 44), LIGHT, 255 * q)

def scene_outro(t, base):  # 41.9 - end
    d = ImageDraw.Draw(base, 'RGBA')
    p = ease_out(prog(t, 42.0, 0.6)); logo(d, base, W/2, 380 - 50 * (1 - p), 1.15, int(255 * p))
    q = ease_out(prog(t, 43.8, 0.5))
    text_c(d, 700 + 40 * (1 - q), 'Votre avenir', F('Black', 120), WHITE, 255 * q)
    text_c(d, 840 + 40 * (1 - q), 'commence ici !', F('Black', 120), PINK, 255 * q)
    r = ease_out(prog(t, 44.6, 0.5))
    if r > 0:
        d.rounded_rectangle((110, 1100, W - 110, 1440), 36, fill=(255, 255, 255, int(235 * r)))
        text_c(d, 1130, 'Inscriptions 2026 – 2027', F('ExtraBold', 50), RED, 255 * r)
        text_c(d, 1200, '77 70 34 36', F('Black', 110), NAVY, 255 * r)
        text_c(d, 1350, 'alhakimcenter.com/inscription', F('SemiBold', 44), BLUE, 255 * r)
        text_c(d, 1500, 'TikTok  @alhakim.center5', F('SemiBold', 44), LIGHT, 255 * r)

SCENES = [(0, 6.4, scene_open), (6.4, 9.3, scene_slogan), (9.3, 16.2, scene_filieres), (16.2, 18.8, scene_numbers),
          (18.8, 26.3, scene_features), (26.3, 29.1, scene_times), (29.1, 32.85, scene_urgent),
          (32.85, 41.9, scene_contact), (41.9, DUR + 1, scene_outro)]

def frame(t):
    base = background(t).convert('RGBA')
    for a, b, fn in SCENES:
        if a - 0.01 <= t < b + 0.25:
            lay = layer(); fn(t, lay)
            fade = 1.0 if t < b else 1 - (t - b) / 0.25          # quick fade-out at scene end
            fin = clamp((t - a) / 0.15) if a > 0 else 1
            paste_scaled(base, lay, 1, W/2, H/2, min(fade, fin))
    d = ImageDraw.Draw(base, 'RGBA')  # progress bar
    d.rectangle((0, H - 10, int(W * t / DUR), H), fill=RED + (255,))
    if t > DUR - 0.6: base = Image.blend(base, Image.new('RGBA', (W, H), (0, 0, 0, 255)), clamp((t - DUR + 0.6) / 0.6))
    return base.convert('RGB')

if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[2] == 'preview':
        for t in [float(x) for x in sys.argv[3].split(',')]:
            frame(t).save(os.path.join(D, f'preview_{t:05.1f}.jpg'), quality=85)
        sys.exit()
    out = os.path.join(D, 'AlHakim-Center-pub-FR.mp4')
    music = os.path.join(D, 'music.mp3'); has_m = os.path.exists(music)
    cmd = ['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
           '-i', os.path.join(D, 'voice.mp3')]
    if has_m:
        cmd += ['-i', music, '-filter_complex',
                f'[2:a]volume=0.16,afade=t=out:st={DUR-2.5}:d=2.5[m];[1:a]adelay=300|300,volume=1.15[v];[v][m]amix=inputs=2:duration=longest:normalize=0,atrim=0:{DUR}[a]',
                '-map', '0:v', '-map', '[a]']
    else:
        cmd += ['-af', 'adelay=300|300', '-map', '0:v', '-map', '1:a']
    cmd += ['-c:v', 'libx264', '-preset', 'medium', '-crf', '20', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k',
            '-t', str(DUR), '-movflags', '+faststart', out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = int(DUR * FPS)
    for i in range(n):
        t = i / FPS - 0.3  # voice is delayed 0.3 s
        p.stdin.write(frame(max(t, 0)).tobytes())
    p.stdin.close(); p.wait(); print(out)
