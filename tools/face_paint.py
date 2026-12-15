"""The Swoopz face prints (0.2.0): the flat artwork that tools/render_pedal.py lays on the 3D box.

    python tools/face_paint.py        writes tools/chassis/face.png (the box top) and tools/chassis/treadle.png (its treadle)

Lacquer-red enamel box, cream screen print, after the layout of the treadle-pitch pedals this one is modelled on: a long
black rocking treadle on the left carrying the name in hollow poster letters (hollow letters, our own drawing), a narrow
column on the right with the pitch ladder, the MODE / MIX / TONE knobs, a KICK toggle, the ENGAGE lamp and footswitch.
Where the maker's mark stands on the real box, ours does: the Greasy.wtf mark. Our spin is the slide-whistle swoosh
that glides under the treadle and out to the footswitch.
Everything is drawn from code with fixed seeds. Nothing is traced or copied. MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402

K = 5                                                # texture pixels per face unit
FONT_BLOCK = os.path.join(HERE, "fonts", "ArchivoBlack-Regular.ttf")
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")

RED = (172, 24, 32)                                  # the lacquer (the 3D box uses the same colour)
CREAM = (238, 228, 208)
BLACK = (18, 18, 20)
CHASSIS = os.path.join(HERE, "chassis")


def font(path, size):
    return ImageFont.truetype(path, int(round(size * K)))


class Paint:
    """A flat RGB print: everything in face units, drawn at K pixels per unit."""

    def __init__(self, w, h, ground):
        self.w, self.h = w, h
        self.im = Image.new("RGB", (int(w * K), int(h * K)), ground)
        self.d = ImageDraw.Draw(self.im)

    def P(self, pts):
        return [(x * K, y * K) for x, y in pts]

    def line(self, pts, w=1.0, fill=CREAM):
        self.d.line(self.P(pts), fill=fill, width=max(1, int(round(w * K))), joint="curve")

    def poly(self, pts, fill=CREAM):
        self.d.polygon(self.P(pts), fill=fill)

    def rect(self, box, fill=None, r=0.0, outline=None, w=1.0):
        b = [v * K for v in box]
        if outline is not None:
            self.d.rounded_rectangle(b, radius=r * K, outline=outline, width=max(1, int(round(w * K))))
        else:
            self.d.rounded_rectangle(b, radius=r * K, fill=fill)

    def disc(self, cx, cy, r, fill=CREAM):
        self.d.ellipse([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], fill=fill)

    def ring(self, cx, cy, r, w, fill=CREAM):
        self.d.ellipse([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], outline=fill, width=max(1, int(round(w * K))))

    def mask_paste(self, mask, xy, fill=CREAM, anchor="mm"):
        """Paste a colour through an L mask centred (or anchored) on xy, face units."""
        px_, py_ = xy[0] * K, xy[1] * K
        ox = px_ - mask.width / 2 if anchor[0] == "m" else (px_ - mask.width if anchor[0] == "r" else px_)
        oy = py_ - mask.height / 2
        self.im.paste(Image.new("RGB", mask.size, fill), (int(round(ox)), int(round(oy))), mask)

    def text(self, xy, s, size, fill=CREAM, path=FONT_SEMI, anchor="mm", track=0.0, sx=1.0, rot=0.0):
        t = text_mask(s, size, path, track, sx, rot)
        if t is not None:
            self.mask_paste(t, xy, fill, anchor)

    def arc_text(self, cx, cy, r, mid_deg, s, size, fill=CREAM, path=FONT_SEMI, track=1.0, inward=True):
        """Text along a circle, its middle at mid_deg (0 = right, counter-clockwise, as drawn on screen with y down:
        180 + a goes round the bottom). inward=True puts the letters' feet toward the centre (the text under a knob)."""
        fnt = font(path, size)
        probe = ImageDraw.Draw(Image.new("L", (4, 4)))
        ws = [probe.textlength(ch, font=fnt) for ch in s]
        gap = track * K
        total = sum(ws) + gap * (len(s) - 1)
        rad = r * K
        a = math.radians(mid_deg) + (total / 2.0) / rad * (1 if inward else -1)
        for ch, w_ in zip(s, ws):
            half = w_ / 2.0
            a -= (half / rad) * (1 if inward else -1)
            cxp, cyp = cx * K + rad * math.cos(a), cy * K - rad * math.sin(a)
            t = Image.new("L", (int(w_) + 8 * K, int(size * K * 1.6)), 0)
            ImageDraw.Draw(t).text((t.width / 2, t.height / 2), ch, font=fnt, fill=255, anchor="mm")
            rot = math.degrees(a) - 90 if inward else math.degrees(a) + 90
            t = t.rotate(rot - 180 if inward else rot, Image.BICUBIC, expand=True)
            self.im.paste(Image.new("RGB", t.size, fill), (int(cxp - t.width / 2), int(cyp - t.height / 2)), t)
            a -= (half / rad + gap / rad) * (1 if inward else -1)


def text_mask(s, size, path=FONT_SEMI, track=0.0, sx=1.0, rot=0.0):
    fnt = font(path, size)
    probe = ImageDraw.Draw(Image.new("L", (4, 4)))
    ws = [probe.textlength(ch, font=fnt) for ch in s]
    total = sum(ws) + track * K * (len(s) - 1)
    asc, desc = fnt.getmetrics()
    t = Image.new("L", (int(total) + 8 * K, asc + desc + 4 * K), 0)
    td = ImageDraw.Draw(t)
    x = 4 * K
    for ch, w_ in zip(s, ws):
        td.text((x, 2 * K), ch, font=fnt, fill=255)
        x += w_ + track * K
    bb = t.getbbox()
    if bb is None:
        return None
    t = t.crop(bb)
    if sx != 1.0:
        t = t.resize((max(1, int(t.width * sx)), t.height), Image.LANCZOS)
    if rot:
        t = t.rotate(rot, Image.BICUBIC, expand=True)
    return t


def dilate(mask, px):
    return mask.filter(ImageFilter.MaxFilter(int(px) * 2 + 1)) if px > 0 else mask


def swoosh_points(x0, y0, x1, y1, bulge, n=80):
    """A glide: a quadratic curve from (x0, y0) to (x1, y1) bowed by `bulge` face units sideways of the chord."""
    mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy) or 1.0
    cx, cy = mx - dy / L * bulge, my + dx / L * bulge
    return [((1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t * t * x1, (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t * t * y1)
            for t in (i / n for i in range(n + 1))]


# ----------------------------------------------------------------------------------------------------------------
# The box top
# ----------------------------------------------------------------------------------------------------------------
def body():
    p = Paint(G.FW, G.FH, RED)
    # the print frame: a heavy line and a hairline inside it
    p.rect([7, 7, G.FW - 7, G.FH - 7], r=16, outline=CREAM, w=2.4)
    p.rect([12, 12, G.FW - 12, G.FH - 12], r=12, outline=CREAM, w=0.8)
    for (sx, sy) in G.SCREWS:
        p.ring(sx, sy, 15.5, 1.1)
        p.ring(sx, sy, 12.2, 0.6)

    # the treadle pocket's rim: a hairline round the cut-out
    cx, cy = G.TREADLE_C
    hw, hl = G.TREADLE_W / 2 + G.POCKET_PAD + 5, G.TREADLE_L / 2 + G.POCKET_PAD + 5
    p.rect([cx - hw, cy - hl, cx + hw, cy + hl], r=10, outline=CREAM, w=0.9)

    # the maker's mark, where the maker's name stands on the real box: top of the right column
    mw = 118
    m = gc_mark.mask(int(mw * K))
    p.mask_paste(m, (336, 52), CREAM)
    p.line([(262, 78), (404, 78)], w=0.8)

    # the pitch ladder: a scale line with a tick at every lamp, TOE at the top, HEEL at the bottom
    x = G.LADDER_X
    for (lx, ly) in G.LADDER:
        p.ring(lx, ly, G.LED_R + 3.4, 0.9)
    p.line([(x - 15, G.LADDER[0][1] - 2), (x - 15, G.LADDER[-1][1] + 2)], w=0.9)
    for (lx, ly) in G.LADDER:
        p.line([(x - 18.5, ly), (x - 11.5, ly)], w=0.8)
    p.text((x, G.LADDER[0][1] - 20), "TOE", 11.5, track=0.7)
    p.text((x, G.LADDER[-1][1] + 21), "HEEL", 11.5, track=0.7)

    # MODE: a ring of ticks (one per family of intervals) round the big knob, and its name
    mx, my = G.MODE
    R = G.KNOB_R["Mode"]
    for i in range(11):
        a = math.radians(-150 + 30 * i + 90)
        r0, r1 = R + 6.5, R + (13.5 if i % 5 == 0 else 10.5)
        p.line([(mx + r0 * math.cos(a), my - r0 * math.sin(a)), (mx + r1 * math.cos(a), my - r1 * math.sin(a))], w=1.0)
    p.text((mx, my + R + 25), "MODE", 15, path=FONT_BLOCK, track=1.2)

    # MIX and TONE
    for name, (kx, ky), lo, hi in (("MIX", G.MIX, "DRY", "WET"), ("TONE", G.TONE, "DARK", "OPEN")):
        R = G.KNOB_R["Mix"]
        for i in range(7):
            a = math.radians(-150 + 50 * i + 90)
            r0, r1 = R + 5.5, R + (11.0 if i in (0, 6) else 8.6)
            p.line([(kx + r0 * math.cos(a), ky - r0 * math.sin(a)), (kx + r1 * math.cos(a), ky - r1 * math.sin(a))], w=0.9)
        p.text((kx, ky + R + 24), name, 13.5, path=FONT_BLOCK, track=1.0)

    # KICK: the header plate, TOE above and OFF below the toggle
    kx, ky = G.KICK
    p.rect([kx - 30, ky - 55, kx + 30, ky - 33], fill=CREAM, r=3)
    p.text((kx, ky - 44), "KICK", 13, fill=RED, path=FONT_BLOCK, track=1.2)
    p.text((kx, ky - 22), "TOE", 10.5, track=0.6)
    p.text((kx, ky + 29), "HEEL", 10.5, track=0.6)
    p.ring(kx, ky, 16.5, 0.9)

    # ENGAGE
    ex, ey = G.ENGAGE_LAMP
    p.ring(ex, ey, G.LED_R + 4.2, 1.0)
    p.text((ex, ey + 25), "ENGAGE", 12.5, path=FONT_BLOCK, track=1.0)
    fx, fy = G.FS
    p.ring(fx, fy, 41, 1.0)

    # our spin: the slide-whistle swoosh, gliding from the heel of the treadle out to the footswitch
    for off, w_ in ((0, 3.4), (7, 1.7), (13, 0.9)):
        pts = swoosh_points(46, 656 + off * 0.2, 322, 644 - off, -46 - off * 0.6)
        p.line(pts, w=w_)
    p.text((150, 678), "ROCK TO SWOOP", 11.5, track=2.2)
    p.text((134, 52), "TREADLE PITCH SHIFTER", 12.5, track=2.0)
    p.line([(36, 78), (232, 78)], w=0.8)
    return p.im


# ----------------------------------------------------------------------------------------------------------------
# The treadle top
# ----------------------------------------------------------------------------------------------------------------
def treadle():
    w, h = G.TREADLE_W, G.TREADLE_L
    p = Paint(w, h, BLACK)
    # a faint satin: broad soft bands, deterministic
    rng = np.random.default_rng(7)
    arr = np.asarray(p.im, np.float32)
    band = np.linspace(0, 1, arr.shape[1], dtype=np.float32)[None, :, None]
    arr = arr + 5.0 * np.cos(band * math.pi * 3.0) + rng.normal(0, 0.8, arr.shape[:2])[:, :, None]
    p.im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    p.d = ImageDraw.Draw(p.im)
    p.rect([5, 5, w - 5, h - 5], r=10, outline=(70, 70, 76), w=1.0)
    p.rect([10, 10, w - 10, h - 10], r=7, outline=CREAM, w=0.7)
    # grip ribs at both ends
    for (v0, v1) in ((16, 66), (h - 66, h - 16)):
        v = v0
        while v < v1:
            p.line([(20, v), (w - 20, v)], w=1.3, fill=(52, 52, 58))
            p.line([(20, v + 2.2), (w - 20, v + 2.2)], w=0.7, fill=(8, 8, 9))
            v += 7.0
    p.text((w / 2, 40), "TOE", 11.5, fill=CREAM, track=1.0, rot=0)
    p.text((w / 2, h - 40), "HEEL", 11.5, fill=CREAM, track=1.0, rot=0)
    # the name: hollow poster letters, reading from the heel up to the toe
    t = text_mask("SWOOPZ", 74, FONT_BLOCK, track=2.0, rot=90)
    scale = (h - 130) * K / t.height
    t = t.resize((max(1, int(t.width * scale * 1.0)), max(1, int(t.height * scale))), Image.LANCZOS)
    t = t.resize((int(min((w - 56) * K, t.width * 1.9)), t.height), Image.LANCZOS)
    cx, cy = w / 2 - 3, h / 2
    o1 = dilate(t, 2.6 * K)                       # cream outline
    o2 = dilate(t, 1.5 * K)                       # black gap between outline and fill
    for m_, col, off in ((o1, CREAM, 0), (o2, BLACK, 0), (t, RED, 0)):
        p.mask_paste(m_, (cx, cy), col)
    # a fine highlight line inside each letter, a printed bevel
    inner = ImageChops.subtract(t, t.filter(ImageFilter.MinFilter(5)))
    p.mask_paste(inner.point(lambda v: v // 3), (cx, cy), (255, 200, 190))
    return p.im


def main():
    os.makedirs(CHASSIS, exist_ok=True)
    body().save(os.path.join(CHASSIS, "face.png"))
    treadle().save(os.path.join(CHASSIS, "treadle.png"))
    print("face_paint: wrote chassis/face.png and chassis/treadle.png")


if __name__ == "__main__":
    main()
