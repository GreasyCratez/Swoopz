#!/usr/bin/env python3
"""Swoopz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The face is ours, not a copy of any pedal: a grape metal-flake box (no red, no treadle copied from anyone), cream
print, a long chrome TREADLE with a black ribbed rubber pad and the "swoopz" wordmark embossed down it, a mint pitch
ladder beside it that climbs with the treadle, a butter-yellow MODE knob, two mint knobs (MIX, TONE), two LEDs in chrome
bezels (ENGAGE mint, KICK butter) over two round chrome footswitches, and the crate mark at the top. The treadle is a
real film strip: the plate tilts in perspective (the toe end shrinks as it goes down, the heel end grows), the chrome's
reflection slides along it and the ladder lights up, so the position reads at a glance.

Tabs (function keys):
  PEDAL   the face (left) and the SWOOP / RANGE panel and the mode chart (right). Q-Links in columns, top to bottom:
          A Mode / Mix / Tone / Engage, B Treadle / Kick, C Rise / Fall / Curve / Quantize, D Engine / Heel / Toe / Level.
  MOTION  the treadle moved for you in MPC time: A Motion / Rate / Shape / Depth, B Rec / Length / Treadle / Kick,
          C Step 1-4, D Step 5-8.
  BENT    the circuit-bent DSP board (tools/bent_board.py, shared by the family; tools/bent_spec.py).

One layout table drives both the TUI.json and the preview renders, so the previews show exactly the geometry the MPC
gets (text is approximate: the MPC draws value labels in Titillium Web).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import shutil
import sys
import tempfile

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402  (registers Swoopz's cream soda mask and slide whistle mascot)

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")
FONT_ARCHIVO = os.path.join(HERE, "fonts", "ArchivoBlack-Regular.ttf")


def _font_shim():
    """bent_board.py draws its board text in Windows' Bahnschrift and Consolas (the family is built on Windows). Away
    from Windows those files are missing, so point the board at stand-ins from tools/fonts and the system: the BENT page
    then renders anywhere, and on Windows nothing changes."""
    if os.path.isfile(os.path.join(bent_board.SYS_FONTS, "bahnschrift.ttf")):
        return
    mono = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
    monob = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
    sub = {"bahnschrift.ttf": FONT_SEMI, "consola.ttf": mono if os.path.isfile(mono) else FONT_MED,
           "consolab.ttf": monob if os.path.isfile(monob) else FONT_SEMI}
    d = tempfile.mkdtemp(prefix="swoopz_fonts_")
    for name, src in sub.items():
        shutil.copyfile(src, os.path.join(d, name))
    bent_board.SYS_FONTS = d


_font_shim()

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/swoop_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "Treadle", "Mode", "Engine", "Mix", "Rise", "Fall", "Curve", "Quantize", "Heel", "Toe", "Tone", "Kick",
          "Engage", "Motion", "Rate", "Shape", "Depth", "Rec", "Length", "Step 1", "Step 2", "Step 3", "Step 4", "Step 5",
          "Step 6", "Step 7", "Step 8", "Sag", "Spring", "Splice", "Clock", "Flutter", "Spiral", "Tracker", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
# Parameters with a list of choices (filled from build/params.json in main()); they open the menu overlay.
MENU_PARAMS = ["Mode", "Engine", "Curve", "Quantize", "Motion", "Rate", "Shape"]
CHOICES = {}
BOOLS = ["Kick", "Engage", "Rec", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette: grape metal flake, cream print, mint and butter accents, chrome
# ------------------------------------------------------------------------------------------------------------------
BODY_HI = (122, 72, 166)        # grape lacquer, lit (top left)
BODY_LO = (48, 20, 78)          # in shade (bottom right)
CREAM = (252, 244, 228)         # the print
CREAM_DIM = (214, 196, 226)
CREAM_SOFT = (234, 222, 240)
DARK = (22, 10, 30)
MINT_INK = (150, 242, 210)
BUTTER_INK = (255, 222, 128)
AMBER = (255, 206, 104)         # the value readout of the choice knobs
MINT_BASE, MINT_LIT = (26, 140, 112), (120, 232, 196)
BUTTER_BASE, BUTTER_LIT = (196, 146, 34), (255, 218, 118)
CREAM_BASE, CREAM_LIT = (210, 200, 184), (252, 248, 238)
CREAM_POINTER = (60, 28, 80)
HID_TOP, HID_BOT = (42, 22, 56), (19, 9, 27)        # the outboard panel: dark plum
BG_TOP, BG_BOT = (24, 20, 30), (10, 8, 13)
MINT_LED = (80, 255, 186)
BUTTER_LED = (255, 196, 56)
RED_LED = (255, 66, 60)
W, HT = 1280, 628
SS = 4

# Face geometry: the left of the screen.
FACE_X, FACE_Y, FACE_W, FACE_H = 16, 8, 470, 612
LCX = 104                      # the left column: MODE, MIX, TONE, ENGAGE
TCX = 318                      # the treadle column: TREADLE, KICK
CELL_W, PILL_W, VAL_H = 120, 104, 18
MODE_Y, MODE_K = 104, 76
MIX_Y, TONE_Y, KNOB_M = 228, 340, 60
KPDY = 28                      # knob bottom -> top of its value slot (the name sits between)
LED_Y, LEDS = 484, 36
CAP_Y = 513                    # footswitch captions
FS_Y, FS = 560, 74
TR_W, TR_H, TR_TOP, TR_FRAMES = 220, 404, 30, 48
TR_PDY, TR_PILL = 6, 150
QGAP = 18                      # Q-Link frame gap round each column's controls
# The outboard panel: SWOOP and RANGE columns of four, then the mode chart.
HID_X, HID_W = 506, 766
HCOLS = [606, 806]
HKNOB = 58
HID_TY = [62, 178, 294, 410]   # item tops (caption centre)
HID_PDY = 18
HCELL_W = 150
HPILL_W, HPILL_H = 150, 44
CHART_X = 932
# The MOTION page
MCOLS = [150, 380, 640, 850]
MINFO_X = 968
def font(path, size):
    return ImageFont.truetype(path, size)


def mont(size, weight="Medium"):
    f = ImageFont.truetype(FONT_MONT, size)
    f.set_variation_by_name(weight)
    return f


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def text_width(text, fnt, track):
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    return sum(tmp.textlength(ch, font=fnt) for ch in text) + track * (len(text) - 1)


def rotated_text(text, fnt, fill, track=1.5, pad=4, ccw=True):
    """Text rotated 90 degrees (ccw: reads bottom to top), as an RGBA image."""
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    widths = [tmp.textlength(ch, font=fnt) for ch in text]
    total = int(sum(widths) + track * (len(text) - 1)) + 2 * pad
    asc, desc = fnt.getmetrics()
    im = Image.new("RGBA", (total, asc + desc + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    tracked(d, (pad, pad), text, fnt, fill, track, anchor="lt")
    return im.rotate(90 if ccw else -90, expand=True, resample=Image.BICUBIC)


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def linear(w, h, c1, c2, angle_deg=90):
    """Linear gradient; angle 90 = top to bottom, 0 = left to right."""
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    p = xx * dx + yy * dy
    t = (p - p.min()) / max(1e-6, p.max() - p.min())
    c1, c2 = np.array(c1, np.float32), np.array(c2, np.float32)
    arr = c1[None, None, :] + (c2 - c1)[None, None, :] * t[..., None]
    return Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "RGB")


def circle_mask(size, r, cx=None, cy=None):
    m = Image.new("L", (size, size), 0)
    cx = size / 2 if cx is None else cx
    cy = size / 2 if cy is None else cy
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m


def glaze(im, shape, box_or_pts, fill, width=0):
    """Composite a translucent ellipse / line / polygon over an RGBA image; returns the new image."""
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    if shape == "ellipse":
        od.ellipse(box_or_pts, fill=fill)
    elif shape == "line":
        od.line(box_or_pts, fill=fill, width=width)
    else:
        od.polygon(box_or_pts, fill=fill)
    return Image.alpha_composite(im, ov)


def hex_points(cx, cy, r, rot=0.0):
    return [(cx + r * math.cos(math.radians(60 * k + rot)), cy + r * math.sin(math.radians(60 * k + rot))) for k in range(6)]


def metal(big, cx, cy, r, base=168, amp=70, lobes=2, rot=-35.0, spin=True, seed=1, tint=(1.0, 1.0, 1.02)):
    """Polished or spun metal disc (RGBA, big x big): brightness swings round the angle (the room reflected in it),
    a lit top-left, fine concentric spin lines."""
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    b = base + amp * np.cos(lobes * (ang - math.radians(rot)))
    b += 22 * np.cos(ang - math.radians(-135))                         # top-left light
    if spin:
        rng = np.random.default_rng(seed)
        rings = rng.normal(0, 1, 4096).astype(np.float32)
        idx = np.clip((rr / max(r, 1) * 4000).astype(np.int32), 0, 4095)
        b += 7 * rings[idx]
    b = np.clip(b, 0, 255)
    rgb = np.stack([b * tint[0], b * tint[1], b * tint[2]], -1)
    a = np.clip((r - rr) * 1.5, 0, 1) * 255
    arr = np.concatenate([np.clip(rgb, 0, 255), a[..., None]], -1).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")





# ------------------------------------------------------------------------------------------------------------------
# Hardware
# ------------------------------------------------------------------------------------------------------------------
def knob_strip(size, base, lit, frames=127, sweep=300.0, pointer=(252, 252, 250)):
    """The pedal's anodised-aluminium knob from above, lit from the top left: a knurled skirt (a fine diamond knurl with
    bright ticks on the lit side), a bevel, a smooth spun top with a concentric sheen and a white line pointer from the
    centre across the rim (Sitarz: the pointer's colour is a parameter, dark on the bone KEY knob). Height map style: every pixel gets a shade from the light, then a colour from the shade."""
    big = size * SS
    c = big / 2
    R = big * 0.455
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - c, yy - c
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    rn = rr / R
    L = np.cos(ang - math.radians(-135))                       # +1 towards the light (top left)
    # skirt
    n_k = 54
    pat = 0.5 * (np.cos(n_k * ang + 24 * rn) + np.cos(n_k * ang - 24 * rn))
    lit_w = np.clip(L * 0.5 + 0.55, 0, 1.2)
    s_sk = 0.78 + 0.26 * L + 0.17 * pat * (0.55 + 0.45 * lit_w)
    s_sk += 0.34 * np.clip(pat - 0.50, 0, 1) * lit_w                       # bright ticks catch the light
    s_sk -= 0.30 * np.clip((rn - 0.93) / 0.07, 0, 1) * (1.15 - 0.6 * lit_w)    # rolled-off outer edge
    # top face
    t = np.clip(rn / 0.80, 0, 1)
    rng = np.random.default_rng(7)
    rings = rng.normal(0, 1, 2048).astype(np.float32)
    ridx = np.clip((rn * 2000).astype(np.int32), 0, 2047)
    s_top = 1.0 + 0.20 * L * t + 0.11 * np.cos(2 * (ang + math.radians(38))) * t ** 2 + 0.018 * rings[ridx]
    s_top += 0.018 * np.cos(rn * 60)
    bevel = np.clip((rn - 0.725) / 0.075, 0, 1)                           # the chamfer between top and skirt
    s_top += bevel * (0.46 * L - 0.04)
    shade = np.where(rn > 0.80, s_sk, s_top)
    shade = np.where(np.abs(rn - 0.80) < 0.012, 0.50, shade)               # the gap line between top and skirt
    base_a = np.array(base, np.float32)
    lit_a = np.array(lit, np.float32)
    dark_a = base_a * 0.18
    sh = shade[..., None]
    col = np.where(sh < 1.0, dark_a + (base_a - dark_a) * np.clip((sh - 0.2) / 0.8, 0, 1),
                   base_a + (lit_a - base_a) * np.clip((sh - 1.0) / 0.45, 0, 1))
    col += np.clip(sh - 1.45, 0, 1) * 160                                  # specular
    a = np.clip((R - rr) * 1.4, 0, 1) * 255
    body = Image.fromarray(np.concatenate([np.clip(col, 0, 255), a[..., None]], -1).astype(np.uint8), "RGBA")
    shadow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse([c - R + big * 0.025, c - R + big * 0.06, c + R + big * 0.045, c + R + big * 0.085],
                                   fill=(30, 24, 16, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(big * 0.03))
    ground = Image.alpha_composite(shadow, body)
    d0 = ImageDraw.Draw(ground)
    d0.ellipse([c - R, c - R, c + R, c + R], outline=tuple(int(v * 0.35) for v in base) + (200,), width=max(1, int(SS * 0.8)))
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        an = math.radians(-90 - sweep / 2 + sweep * v)
        im = ground.copy()
        ux, uy = math.cos(an), math.sin(an)
        px, py = -uy, ux
        half = big * 0.036

        def quad(r0, r1, hw, ox=0.0, oy=0.0):
            return [(c + ux * r0 + px * hw + ox, c + uy * r0 + py * hw + oy), (c + ux * r1 + px * hw + ox, c + uy * r1 + py * hw + oy),
                    (c + ux * r1 - px * hw + ox, c + uy * r1 - py * hw + oy), (c + ux * r0 - px * hw + ox, c + uy * r0 - py * hw + oy)]
        dd = ImageDraw.Draw(im)
        dd.polygon(quad(R * 0.02, R * 0.90, half + SS * 0.9, SS * 0.7, SS * 0.9), fill=tuple(int(v * 0.30) for v in base) + (150,))   # slot shade
        dd.polygon(quad(R * 0.02, R * 0.90, half), fill=tuple(pointer) + (255,))                                                    # the white pointer
        dd.line([(c + ux * R * 0.04 + px * half * 0.55, c + uy * R * 0.04 + py * half * 0.55),
                 (c + ux * R * 0.88 + px * half * 0.55, c + uy * R * 0.88 + py * half * 0.55)], fill=tuple(min(255, v + 30) for v in pointer) + (255,), width=max(1, SS // 2))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def chrome_ring(big, c, r_out, r_in, base=170, amp=60, rot=-40):
    """A flat chrome ring (washer): the metal disc with its middle left for the next part."""
    im = metal(big, c, c, r_out, base=base, amp=amp, lobes=2, rot=rot, spin=False)
    m = Image.new("L", (big, big), 255)
    ImageDraw.Draw(m).ellipse([c - r_in, c - r_in, c + r_in, c + r_in], fill=0)
    im.putalpha(ImageChops.multiply(im.getchannel("A"), m))
    return im


def stomp(size, pressed=False):
    """A round chrome footswitch from above, as on the pedal: a washer, a knurled collar, a dark gap, a polished bezel and a
    brushed, slightly domed cap. (The real pedal's collar is a hex nut; the brief asks for round.)"""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - big * 0.47 + SS * 2, c - big * 0.47 + SS * 5, c + big * 0.47 + SS * 2, c + big * 0.47 + SS * 5],
                               fill=(40, 32, 20, 130))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.485, base=160, amp=54, lobes=2, rot=-40, spin=False))   # washer
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.485, c - big * 0.485, c + big * 0.485, c + big * 0.485], outline=(96, 94, 92, 255), width=SS)
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.43, base=196, amp=60, lobes=3, rot=-30, spin=False))     # collar
    d = ImageDraw.Draw(im)
    for k in range(72):                                                                                              # its knurl
        a = 2 * math.pi * k / 72
        lit = math.cos(a + math.radians(135))
        col = (255, 255, 255, int(40 + 90 * max(0.0, lit))) if k % 2 == 0 else (60, 60, 64, int(60 + 60 * max(0.0, -lit)))
        d.line([(c + math.cos(a) * big * 0.395, c + math.sin(a) * big * 0.395), (c + math.cos(a) * big * 0.428, c + math.sin(a) * big * 0.428)],
               fill=col, width=max(1, int(SS * 0.7)))
    d.ellipse([c - big * 0.43, c - big * 0.43, c + big * 0.43, c + big * 0.43], outline=(90, 90, 94, 255), width=SS)
    d.ellipse([c - big * 0.375, c - big * 0.375, c + big * 0.375, c + big * 0.375], fill=(44, 44, 48, 255))          # the gap
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.355, base=158, amp=74, lobes=2, rot=140, spin=False))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.355, c - big * 0.355, c + big * 0.355, c + big * 0.355], outline=(84, 84, 90, 255), width=SS)
    dy = SS * 2 if pressed else 0
    capr = big * (0.285 if not pressed else 0.27)
    d.ellipse([c - capr - SS * 2, c - capr - SS * 2 + dy, c + capr + SS * 2, c + capr + SS * 2 + dy], fill=(80, 80, 86, 255))
    im = Image.alpha_composite(im, metal(big, c, c + dy, capr, base=216, amp=30, lobes=2, rot=-40, spin=True, seed=3))
    sheen = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sheen).ellipse([c - capr * 0.62, c - capr * 0.70 + dy, c + capr * 0.05, c - capr * 0.10 + dy], fill=(255, 255, 255, 70))
    im = Image.alpha_composite(im, sheen.filter(ImageFilter.GaussianBlur(capr * 0.12)))
    return downsample(im, size, size)


def lever_strip(w, h, positions, disc, deco=None):
    """A toggle cell: the lever disc at the top, the legend below it (printed into the cell, so a Q-Link frame never
    cuts it). deco(draw, bw, bh) draws the legend at SS x scale."""
    bw, bh = w * SS, h * SS
    base = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    if deco:
        deco(ImageDraw.Draw(base), bw, bh)
    strip = Image.new("RGBA", (w, h * len(positions)), (0, 0, 0, 0))
    for fi, pos in enumerate(positions):
        im = base.copy()
        tg = toggle_disc(disc * SS, disc * SS / 2, pos)
        im.alpha_composite(tg, (int(bw / 2 - disc * SS / 2), 0))
        strip.paste(downsample(im, w, h), (0, fi * h))
    return strip


def small_lever_strip(size, positions):
    big = size * SS
    strip = Image.new("RGBA", (size, size * len(positions)), (0, 0, 0, 0))
    for fi, pos in enumerate(positions):
        strip.paste(downsample(toggle_disc(big, big / 2, pos), size, size), (0, fi * size))
    return strip



def toggle_disc(big, c, pos, cy=None):
    """Mini toggle from above: knurled ring nut, hex nut, bushing, chrome bat (pos -1 / 0 / 1)."""
    cy = c if cy is None else cy
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - big * 0.44 + SS * 2, cy - big * 0.44 + SS * 4, c + big * 0.44 + SS * 2, cy + big * 0.44 + SS * 4],
                               fill=(30, 24, 16, 110))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(SS * 3)))
    ring_r = big * 0.44
    im = Image.alpha_composite(im, metal(big, c, cy, ring_r, base=150, amp=45, lobes=1, rot=-135, spin=False))
    d = ImageDraw.Draw(im)
    for k in range(64):                                   # the knurl
        a = 2 * math.pi * k / 64
        lit = math.cos(a + math.radians(135))
        col = (255, 255, 255, int(50 + 70 * max(0.0, lit))) if k % 2 == 0 else (30, 30, 34, int(80 + 60 * max(0.0, -lit)))
        d.line([(c + math.cos(a) * ring_r * 0.78, cy + math.sin(a) * ring_r * 0.78),
                (c + math.cos(a) * ring_r * 0.99, cy + math.sin(a) * ring_r * 0.99)], fill=col, width=max(1, int(SS * 0.9)))
    d.ellipse([c - ring_r, cy - ring_r, c + ring_r, cy + ring_r], outline=(40, 40, 44, 220), width=SS)
    hx = hex_points(c, cy, big * 0.34, 0)
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(hx, fill=255)
    nut = metal(big, c, cy, big * 0.34, base=180, amp=55, lobes=1, rot=-135, spin=False)
    nut.putalpha(ImageChops.multiply(nut.getchannel("A"), m))
    im = Image.alpha_composite(im, nut)
    d = ImageDraw.Draw(im)
    d.polygon(hx, outline=(70, 70, 76, 255))
    im = Image.alpha_composite(im, metal(big, c, cy, big * 0.20, base=170, amp=60, lobes=1, rot=-135, spin=False))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.12, cy - big * 0.12, c + big * 0.12, cy + big * 0.12], fill=(34, 32, 36, 255))
    tip = (c + pos * big * 0.27, cy)
    if pos:
        for k in range(16, 0, -1):
            t = k / 16
            w_ = big * (0.06 + 0.035 * (1 - t))
            px_ = c + (tip[0] - c) * t
            col = mix((252, 252, 252), (120, 120, 128), 0.2 + 0.55 * (1 - t))
            d.ellipse([px_ - w_, cy - w_, px_ + w_, cy + w_], fill=rgba(col))
    ball = metal(big, tip[0], tip[1], big * (0.095 if pos else 0.125), base=200, amp=50, lobes=1, rot=-135, spin=False)
    im = Image.alpha_composite(im, ball)
    return glaze(im, "ellipse", [tip[0] - big * 0.05, tip[1] - big * 0.065, tip[0] + big * 0.0, tip[1] - big * 0.02], (255, 255, 255, 210))



def led_strip(size, colours):
    """LED: chrome bezel and a lens per frame (None = dark)."""
    big = size * SS
    c = big / 2
    strip = Image.new("RGBA", (size, size * len(colours)), (0, 0, 0, 0))
    for fi, col in enumerate(colours):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        if col:
            glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse([c - big * 0.48, c - big * 0.48, c + big * 0.48, c + big * 0.48], fill=rgba(col, 150))
            im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.10)))
        sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(sh).ellipse([c - big * 0.34, c - big * 0.30, c + big * 0.38, c + big * 0.40], fill=(0, 0, 0, 140))
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(SS * 2)))
        im = Image.alpha_composite(im, metal(big, c, c, big * 0.34, base=178, amp=62, lobes=2, rot=-40, spin=False))
        d = ImageDraw.Draw(im)
        d.ellipse([c - big * 0.22, c - big * 0.22, c + big * 0.22, c + big * 0.22], fill=(30, 30, 34, 255))
        lens = col if col else (112, 116, 112)
        d.ellipse([c - big * 0.17, c - big * 0.17, c + big * 0.17, c + big * 0.17], fill=rgba(lens))
        if col:
            d.ellipse([c - big * 0.09, c - big * 0.09, c + big * 0.09, c + big * 0.09], fill=rgba(mix(col, (255, 255, 255), 0.6)))
        im = glaze(im, "ellipse", [c - big * 0.10, c - big * 0.13, c - big * 0.01, c - big * 0.06], (255, 255, 255, 150))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def pill_button(text, on, w, h, colour, text_on=DARK, sub=None, led=None):
    """A touch button. led = the lamp colour of a latching button: a small LED in a chrome bezel at the left end of the
    pill, lit while the button is engaged and dark while it is off, so its state reads at a glance like the footswitch
    LEDs on the face."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=min(h, 22) * SS / 2,
                        fill=rgba(colour) if on else (0, 0, 0, 80), outline=rgba(colour), width=int(SS * 1.6))
    tc = rgba(text_on) if on else rgba(colour)
    tx = w * SS / 2
    if led:
        ls = int(h * 0.62)                                        # the LED's frame, like the face LEDs but smaller
        lamp = frame(led_strip(ls, [None, led]), 1 if on else 0, 2).resize((ls * SS, ls * SS), Image.LANCZOS)
        fade = Image.new("L", lamp.size, 0)                       # round off the glow: the strip's square frame clips it
        ImageDraw.Draw(fade).ellipse([ls * SS * 0.06] * 2 + [ls * SS * 0.94] * 2, fill=255)
        fade = fade.filter(ImageFilter.GaussianBlur(ls * SS * 0.06))
        lamp.putalpha(Image.fromarray((np.asarray(lamp.getchannel("A"), np.float32) * np.asarray(fade, np.float32) / 255).astype(np.uint8)))
        lx, ly = int(h * SS * 0.50 - ls * SS / 2 + SS * 2), int((h * SS - ls * SS) / 2)
        big.alpha_composite(lamp, (lx, ly))
        tx = (lx + ls * SS + w * SS - SS * 6) / 2                 # the text centred in the room right of the LED
    if sub:
        tracked(d, (tx, h * SS * 0.40), text, mont(int(h * SS * 0.42), "Bold"), tc, track=SS)
        tracked(d, (tx, h * SS * 0.76), sub, font(FONT_SEMI, 15 * SS), tc, track=SS * 1.2)
    else:
        tracked(d, (tx, h * SS / 2), text, font(FONT_SEMI, int(min(h * 0.46, 19) * SS)), tc, track=SS * 1.2)
    return downsample(big, w, h)


def round_button(size, label, on, colour=CREAM, fpx=17):
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if on:
        glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([big * 0.02, big * 0.02, big * 0.98, big * 0.98], fill=rgba(colour, 130))
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.06)))
    d = ImageDraw.Draw(im)
    d.ellipse([big * 0.08, big * 0.08, big * 0.92, big * 0.92], fill=rgba(colour) if on else (26, 25, 24, 255),
              outline=rgba(colour), width=int(SS * 2.2))
    tracked(d, (c, c), label, font(FONT_SEMI, int(fpx * SS)), rgba(DARK) if on else rgba(colour), track=SS * 0.6)
    return downsample(im, size, size)




def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def wood(w, h, seed=5):
    """Teak grain running the length of the upright box: long streaks, a few darker lines, a little figure."""
    rng = np.random.default_rng(seed)
    small = rng.normal(0, 1, (max(2, h // 24), w)).astype(np.float32)
    streaks = np.asarray(Image.fromarray(small).resize((w, h), Image.BILINEAR), np.float32)
    xx = np.arange(w, dtype=np.float32)
    lines = np.zeros(w, np.float32)
    for _ in range(26):
        c, s = rng.uniform(0, w), rng.uniform(0.6, 2.4)
        lines += np.exp(-((xx - c) / s) ** 2) * rng.uniform(0.4, 1.0)
    yy = np.arange(h, dtype=np.float32)[:, None]
    wav = np.sin(yy / 90.0 + xx[None, :] / 60.0) * 1.6
    shift = np.clip(np.round(wav).astype(np.int32), -3, 3)
    lines2 = lines[np.clip(np.arange(w)[None, :] + shift, 0, w - 1)]
    return streaks * 5.0 - lines2 * 16.0


def enclosure(im, x0, y0, w, h, top, bot, radius=24, grain=None, seed=1, edge=(60, 26, 12, 235), hl=(255, 236, 200, 90),
              shadow=170, noise=1.0):
    """Rounded box: soft drop shadow, lacquered body (wood grain when given), a faint top-left edge light."""
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 4, y0 + 7, x0 + w + 4, y0 + h + 7], radius=radius, fill=(0, 0, 0, shadow))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    body = np.array(linear(w, h, top, bot, 62), np.float32)
    rng = np.random.default_rng(seed)
    body += rng.normal(0, noise, (h, w)).astype(np.float32)[..., None]
    if grain is not None:
        body += grain[..., None] * np.array([1.0, 0.62, 0.40], np.float32)[None, None, :]
    body_im = Image.fromarray(np.clip(body + 0.5, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    im.paste(body_im, (x0, y0), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=radius, outline=edge, width=2)
    hlim = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(hlim).rounded_rectangle([x0 + 2, y0 + 2, x0 + w - 3, y0 + h - 3], radius=radius - 2, outline=hl, width=2)
    hm = Image.new("L", im.size, 0)
    ImageDraw.Draw(hm).polygon([(x0, y0), (x0 + w * 0.8, y0), (x0, y0 + h * 0.6)], fill=255)
    hlim.putalpha(ImageChops.multiply(hlim.getchannel("A"), hm.filter(ImageFilter.GaussianBlur(40))))
    im.alpha_composite(hlim)
    # a clear-coat sheen down the lit side
    sheen = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sheen).rounded_rectangle([x0 + w * 0.06, y0 + 14, x0 + w * 0.20, y0 + h - 14], radius=30, fill=(255, 230, 200, 26))
    sm = Image.new("L", im.size, 0)
    sm.paste(m, (x0, y0))
    sheen.putalpha(ImageChops.multiply(sheen.getchannel("A"), sm))
    im.alpha_composite(sheen.filter(ImageFilter.GaussianBlur(18)))
    return m


def side_jack(im, x, y, left, h=46):
    """A jack on the box side, seen edge-on: a black block standing out past the edge, a sliver of chrome at the nut."""
    w = 13
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    yy, xx = np.mgrid[0:h * SS, 0:w * SS].astype(np.float32)
    u = xx / (w * SS) if left else 1 - xx / (w * SS)
    b = 20 + 30 * np.sin(np.clip(u, 0, 1) * math.pi * 0.8) + 16 * np.cos((yy / (h * SS) - 0.2) * math.pi)
    arr = np.clip(np.stack([b, b, b * 1.04], -1), 0, 255)
    m = Image.new("L", big.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=4 * SS, fill=255)
    big = Image.fromarray(arr.astype(np.uint8), "RGB").convert("RGBA")
    big.putalpha(m)
    ImageDraw.Draw(big).line([(3 * SS, SS), (w * SS - 3 * SS, SS)], fill=(120, 120, 126, 200), width=SS)
    nut = downsample(big, w, h)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    x0 = x - w + 5 if left else x - 5
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 2, y - h // 2 + 4, x0 + w + 2, y + h // 2 + 4], radius=3, fill=(0, 0, 0, 130))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3)))
    im.alpha_composite(nut, (x0, y - h // 2))


def crate_mark(d, cx, cy, s, col, fill):
    """Our record crate: an open slatted box seen from the front, a record peeking out."""
    w, h = 26 * s, 17 * s
    d.ellipse([cx - 9 * s, cy - h / 2 - 9 * s, cx + 9 * s, cy - h / 2 + 9 * s], outline=rgba(col), width=max(1, int(1.6 * s)))
    d.ellipse([cx - 2.4 * s, cy - h / 2 - 2.4 * s, cx + 2.4 * s, cy - h / 2 + 2.4 * s], fill=rgba(col))
    d.rectangle([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], fill=rgba(fill), outline=rgba(col), width=max(1, int(1.8 * s)))
    for k in (-1, 1):
        d.line([(cx + k * w / 6, cy - h / 2), (cx + k * w / 6, cy + h / 2)], fill=rgba(col), width=max(1, int(1.4 * s)))
    d.line([(cx - w / 2, cy), (cx + w / 2, cy)], fill=rgba(col), width=max(1, int(1.2 * s)))

FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a



# ------------------------------------------------------------------------------------------------------------------
# Swoopz's own parts: metal flake, the treadle film strip, the wordmark
# ------------------------------------------------------------------------------------------------------------------
def flake(im, x0, y0, w, h, mask, seed=80, count=2600):
    """Metal flake in the lacquer: tiny bright and dark specks, clipped to the box."""
    rng = np.random.default_rng(seed)
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for _ in range(count):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        lit = rng.uniform()
        r = rng.uniform(0.4, 1.1)
        if lit > 0.55:
            col = (255, 236, 255, int(40 + 120 * (lit - 0.55) / 0.45))
        else:
            col = (20, 4, 34, int(30 + 50 * lit))
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    ov.putalpha(ImageChops.multiply(ov.getchannel("A"), mask))
    im.alpha_composite(ov, (x0, y0))


def wordmark(size, fill=CREAM, track=0.04, swoosh=True, shadow=None):
    """'swoopz' in a heavy face, lowercase; the two o's are joined by a swooping trail (a slide whistle's glide) that
    leaves the z. Returns an RGBA image."""
    f = font(FONT_ARCHIVO, int(size * SS))
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    word = "swoopz"
    widths = [tmp.textlength(ch, font=f) for ch in word]
    tr = track * size * SS
    tw = int(sum(widths) + tr * (len(word) - 1))
    asc, desc = f.getmetrics()
    pad = int(size * SS * 0.5)
    im = Image.new("RGBA", (tw + 2 * pad, asc + desc + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = pad
    xs = []
    for ch, w_ in zip(word, widths):
        xs.append(x)
        if shadow:
            d.text((x + SS * 1.5, pad + SS * 2), ch, font=f, fill=rgba(shadow, 150))
        d.text((x, pad), ch, font=f, fill=rgba(fill))
        x += w_ + tr
    if swoosh:
        # a swoosh under the word, rising from the s to past the z: the glide of a slide whistle
        base_y = pad + asc + desc * 0.15
        x0, x1 = xs[0] + widths[0] * 0.2, xs[-1] + widths[-1] + pad * 0.55
        y0, y1 = base_y + desc * 0.30, pad + asc * 0.30
        cxp, cyp = x0 + (x1 - x0) * 0.80, base_y + desc * 1.05
        prev = None
        for i in range(61):
            t = i / 60
            px = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * cxp + t * t * x1
            py = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cyp + t * t * y1
            if prev:
                wdt = max(1, int(size * SS * (0.025 + 0.085 * math.sin(t * math.pi * 0.9))))
                d.line([prev, (px, py)], fill=rgba(fill), width=wdt)
                d.ellipse([px - wdt / 2, py - wdt / 2, px + wdt / 2, py + wdt / 2], fill=rgba(fill))
            prev = (px, py)
    bb = im.getbbox()
    return downsample(im.crop(bb), max(1, (bb[2] - bb[0]) // SS), max(1, (bb[3] - bb[1]) // SS))


def _homography(src, dst):
    """Coefficients for PIL's PERSPECTIVE transform mapping output points dst -> input points src."""
    A, B = [], []
    for (x, y), (u, v) in zip(dst, src):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); B.append(u)
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y]); B.append(v)
    return np.linalg.solve(np.array(A, np.float64), np.array(B, np.float64)).tolist()


def treadle_plate(pw, ph, k):
    """The flat treadle plate seen square-on, at k x scale: a chrome frame, a black rubber pad with ribs, the wordmark
    embossed down the pad (reading from the heel up to the toe)."""
    w, h = pw * k, ph * k
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=int(26 * k), fill=255)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = xx / w
    b = 150 + 70 * np.cos((u - 0.3) * math.pi * 1.4) + 10 * np.sin(yy / (9.0 * k))
    chrome = np.stack([b * 0.97, b * 0.98, b * 1.03, np.full_like(b, 255)], -1)
    im = Image.fromarray(np.clip(chrome, 0, 255).astype(np.uint8), "RGBA")
    im.putalpha(m)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=int(26 * k), outline=(70, 70, 78, 255), width=max(1, int(1.5 * k)))
    # the rubber pad
    inset = int(13 * k)
    pad_box = [inset, inset + int(4 * k), w - inset, h - inset - int(4 * k)]
    d.rounded_rectangle(pad_box, radius=int(16 * k), fill=(30, 28, 34, 255))
    for y in range(pad_box[1] + int(10 * k), pad_box[3] - int(6 * k), int(11 * k)):          # ribs
        d.line([(pad_box[0] + int(8 * k), y), (pad_box[2] - int(8 * k), y)], fill=(58, 56, 64, 255), width=max(1, int(3 * k)))
        d.line([(pad_box[0] + int(8 * k), y + int(3 * k)), (pad_box[2] - int(8 * k), y + int(3 * k))], fill=(14, 12, 18, 255),
               width=max(1, int(1.5 * k)))
    # the wordmark embossed in the rubber, reading heel -> toe
    wm = wordmark(int(48 * k / 2), fill=(70, 66, 78), swoosh=False)
    wm = wm.rotate(90, expand=True, resample=Image.BICUBIC)
    sc = min((pad_box[2] - pad_box[0]) * 0.62 / wm.width, (pad_box[3] - pad_box[1]) * 0.62 / wm.height)
    wm = wm.resize((max(1, int(wm.width * sc)), max(1, int(wm.height * sc))), Image.LANCZOS)
    cx, cy = (pad_box[0] + pad_box[2]) // 2, (pad_box[1] + pad_box[3]) // 2 + int(20 * k)
    hi = Image.new("RGBA", wm.size, (120, 116, 128, 0))
    hi.putalpha(wm.getchannel("A"))
    im.alpha_composite(hi, (cx - wm.width // 2 - int(1 * k), cy - wm.height // 2 - int(1 * k)))
    im.alpha_composite(wm, (cx - wm.width // 2, cy - wm.height // 2))
    # four rivets at the corners of the pad
    for rx, ry in ((inset * 0.55, inset * 0.55), (w - inset * 0.55, inset * 0.55), (inset * 0.55, h - inset * 0.55),
                   (w - inset * 0.55, h - inset * 0.55)):
        r = 3.6 * k
        d.ellipse([rx - r, ry - r, rx + r, ry + r], fill=(210, 210, 216, 255), outline=(90, 90, 96, 255))
    return im


def treadle_strip(frames=TR_FRAMES):
    """The TREADLE film strip (frame 0 = heel down / toe up, last = toe down), TR_W x TR_H per frame. Each frame: the
    dark well the treadle sits in, the plate in perspective about its axle, its shadow, the chrome's reflection band,
    and the pitch ladder at the right (13 mint lamps, lit from the heel up to the treadle's position)."""
    k = 2
    W2, H2 = TR_W * k, TR_H * k
    pw, ph = 150, 352
    plate = treadle_plate(pw, ph, k)
    pcx = 96 * k                     # the plate's centre in the cell
    top = 26 * k                     # the plate's toe end when flat
    piv = top + ph * k * 0.62        # the axle (nearer the heel)
    F = 700.0 * k
    base = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    well = [pcx - pw * k / 2 - 10 * k, top - 14 * k, pcx + pw * k / 2 + 10 * k, top + ph * k + 14 * k]
    d.rounded_rectangle(well, radius=30 * k, fill=(16, 8, 22, 255), outline=(90, 60, 120, 255), width=int(1.5 * k))
    for sgn in (-1, 1):                                                       # the axle bolts
        bx = pcx + sgn * (pw * k / 2 + 3 * k)
        d.ellipse([bx - 7 * k, piv - 7 * k, bx + 7 * k, piv + 7 * k], fill=(170, 170, 178, 255), outline=(60, 60, 66, 255),
                  width=k)
        d.line([(bx - 4 * k, piv), (bx + 4 * k, piv)], fill=(70, 70, 76, 255), width=k)
    lad_x, lad_top, lad_bot = 196 * k, 46 * k, 360 * k
    small = font(FONT_SEMI, 12 * k)
    tracked(d, (lad_x, 22 * k), "TOE", small, rgba(CREAM_DIM), track=k)
    tracked(d, (lad_x, 384 * k), "HEEL", small, rgba(CREAM_DIM), track=k)
    strip = Image.new("RGBA", (TR_W, TR_H * frames), (0, 0, 0, 0))
    max_tilt = math.radians(10.0)
    for fi in range(frames):
        v = fi / (frames - 1)
        th = (v - 0.5) * 2 * max_tilt                  # + = toe down (the toe end goes away from you)

        def proj(x, y):
            u = y - piv
            z = u * math.sin(th)                       # toe (u < 0) going down = away
            s = F / (F - z)
            return pcx + (x - pcx) * s, piv + u * math.cos(th) * s
        corners_flat = [(pcx - pw * k / 2, top), (pcx + pw * k / 2, top), (pcx + pw * k / 2, top + ph * k), (pcx - pw * k / 2, top + ph * k)]
        quad = [proj(x, y) for x, y in corners_flat]
        src = [(0, 0), (pw * k, 0), (pw * k, ph * k), (0, ph * k)]
        coeffs = _homography(src, quad)
        warped = plate.transform((W2, H2), Image.PERSPECTIVE, coeffs, Image.BICUBIC)
        im = base.copy()
        # shadow under the raised end
        sh = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
        off = 4 * k + 6 * k * abs(v - 0.5) * 2
        ImageDraw.Draw(sh).polygon([(x + 2 * k, y + off) for x, y in quad], fill=(0, 0, 0, 170))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5 * k)))
        # tilt shading: the end that rises catches the light
        a = np.asarray(warped, np.float32)
        yy = np.arange(H2, dtype=np.float32)[:, None]
        rel = np.clip((yy - piv) / (ph * k), -1, 1)
        shade = 1.0 + (-rel) * (v - 0.5) * 0.34
        a[..., :3] *= shade[..., None]
        # the chrome's reflection band slides along the plate with the tilt
        band_y = top + ph * k * (0.86 - 0.70 * v)
        band = np.exp(-((yy - band_y) / (26.0 * k)) ** 2) * 70
        frame_only = (a[..., 0] > 100).astype(np.float32)               # the chrome, not the rubber pad
        a[..., :3] += (band * frame_only)[..., None]
        warped = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")
        im.alpha_composite(warped)
        # the pitch ladder
        dd = ImageDraw.Draw(im)
        lit_n = int(round(v * 12))
        for i in range(13):
            y = lad_bot - (lad_bot - lad_top) * i / 12
            r = 5.2 * k
            if i <= lit_n:
                glow = 0.55 + 0.45 * (1.0 if i == lit_n else 0.0)
                col = mix(MINT_BASE, MINT_LED, glow)
                if i == lit_n:
                    g = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
                    ImageDraw.Draw(g).ellipse([lad_x - r * 2.6, y - r * 2.6, lad_x + r * 2.6, y + r * 2.6], fill=rgba(MINT_LED, 120))
                    im.alpha_composite(g.filter(ImageFilter.GaussianBlur(4 * k)))
                    dd = ImageDraw.Draw(im)
                dd.ellipse([lad_x - r, y - r, lad_x + r, y + r], fill=rgba(col), outline=(10, 40, 30, 255), width=k)
                dd.ellipse([lad_x - r * 0.4, y - r * 0.5, lad_x + r * 0.1, y - r * 0.1], fill=(255, 255, 255, 140))
            else:
                dd.ellipse([lad_x - r, y - r, lad_x + r, y + r], fill=(46, 60, 56, 255), outline=(8, 16, 14, 255), width=k)
        strip.paste(downsample(im, TR_W, TR_H), (0, fi * TR_H))
    return strip


# ------------------------------------------------------------------------------------------------------------------
# The PEDAL page: the face and the outboard panel
# ------------------------------------------------------------------------------------------------------------------
FACE_KNOBS = [("Mode", MODE_Y, MODE_K, "knob_mode.png", "MODE", BUTTER_INK),
              ("Mix", MIX_Y, KNOB_M, "knob_mint.png", "MIX", MINT_INK),
              ("Tone", TONE_Y, KNOB_M, "knob_mint.png", "TONE", MINT_INK)]


def draw_face(im):
    x0, y0, w, h = FACE_X, FACE_Y, FACE_W, FACE_H
    m = enclosure(im, x0, y0, w, h, BODY_HI, BODY_LO, radius=22, seed=80, edge=(30, 10, 48, 235), hl=(255, 230, 255, 90))
    flake(im, x0, y0, w, h, m)
    for jy in (150, 260):
        side_jack(im, x0, jy, True)
        side_jack(im, x0 + w, jy, False)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0 + 9, y0 + 9, x0 + w - 10, y0 + h - 10], radius=16, outline=rgba(CREAM, 70), width=1)
    # the crate mark and maker at the top of the left column
    crate_mark(d, LCX - 52, 34, 0.78, CREAM, mix(BODY_HI, BODY_LO, 0.5))
    tracked(d, (LCX + 14, 36), "GREASYCRATEZ", font(FONT_SEMI, 14), rgba(CREAM, 230), track=1.2)
    lab = mont(16, "Bold")
    for p, ky, size, strip, name, ink in FACE_KNOBS:
        tracked(d, (LCX, ky + size // 2 + 14), name, lab, rgba(ink), track=1.0)
    note = font(FONT_SEMI, 13)
    for ky, lo, hi in ((MIX_Y, "DRY", "WET"), (TONE_Y, "DARK", "OPEN")):
        tracked(d, (LCX - KNOB_M / 2 - 3, ky + 20), lo, note, rgba(CREAM_DIM), track=0.4, anchor="rm")
        tracked(d, (LCX + KNOB_M / 2 + 3, ky + 20), hi, note, rgba(CREAM_DIM), track=0.4, anchor="lm")
    cf = mont(15, "Bold")
    tracked(d, (LCX, CAP_Y), "ENGAGE", cf, rgba(CREAM), track=1.2)
    tracked(d, (TCX, CAP_Y), "KICK", cf, rgba(CREAM), track=1.4)


CHART = [("SHIFT", "heel = input, toe = interval", MINT_INK,
          ["2 OCT UP", "OCT UP", "5TH UP", "4TH UP", "2ND DOWN", "4TH DOWN", "5TH DOWN", "OCT DOWN", "2 OCT DOWN",
           "DIVE BOMB  -3 OCT", "CUSTOM  HEEL > TOE"]),
         ("HARMONY", "input kept, voice glides", BUTTER_INK,
          ["OCT DN > OCT UP", "5TH > 4TH DN", "4TH > 3RD DN", "5TH > b7 UP", "5TH > 6TH UP", "4TH > 5TH UP",
           "3RD > 4TH UP", "b3 > 3RD UP", "2ND > 3RD UP", "OCT UP > OCT DN"]),
         ("DETUNE", "toe = the widest", CREAM_SOFT, ["LITE  8 CENTS", "DEEP  22 CENTS"])]

HID_COLS = [
    dict(title="SWOOP", ink=MINT_INK,
         items=[("knob", "RISE", "Rise", "glide toward the toe", ("FAST", "SLOW"), "knob_hm.png"),
                ("knob", "FALL", "Fall", "glide back to the heel", ("FAST", "SLOW"), "knob_hm.png"),
                ("menu", "CURVE", "Curve", "how the sweep bends", None, "knob_hb.png"),
                ("menu", "QUANTIZE", "Quantize", "snap the sweep to notes", None, "knob_hb.png")]),
    dict(title="RANGE", ink=BUTTER_INK,
         items=[("menu", "ENGINE", "Engine", "single notes or chords", None, "knob_hb.png"),
                ("knob", "HEEL", "Heel", "CUSTOM mode's heel", ("-3 OCT", "+2 OCT"), "knob_hc.png"),
                ("knob", "TOE", "Toe", "CUSTOM mode's toe", ("-3 OCT", "+2 OCT"), "knob_hc.png"),
                ("knob", "LEVEL", "Level", "output", ("-30", "+6 dB"), "knob_hc.png")]),
]


def hidden_panel(im):
    """The right part: dark plum, a cream edge line, SWOOP and RANGE columns, the mode chart."""
    x0, y0, w, h = HID_X, FACE_Y, HID_W, FACE_H
    enclosure(im, x0, y0, w, h, HID_TOP, HID_BOT, radius=20, seed=23, edge=(12, 4, 18, 255), hl=(255, 230, 255, 40),
              shadow=190, noise=1.4)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0 + 8, y0 + 8, x0 + w - 9, y0 + h - 9], radius=14, outline=rgba(CREAM, 60), width=1)
    head = mont(17, "Bold")
    lab = mont(16, "Bold")
    note = font(FONT_SEMI, 15)
    for col, spec in enumerate(HID_COLS):
        cx = HCOLS[col]
        tracked(d, (cx, 30), spec["title"], head, rgba(spec["ink"]), track=4.0)
        for item, ty in enumerate(HID_TY):
            kind, name, param, cap, ends, strip = spec["items"][item]
            tracked(d, (cx, ty), cap, note, rgba(CREAM_DIM), track=0.6)
            ky = ty + 8 + HKNOB // 2
            tracked(d, (cx, ty + 73), name, lab, rgba(CREAM), track=0.8)
            if ends:
                for sgn, word, anc in ((-1, ends[0], "rm"), (1, ends[1], "lm")):
                    tracked(d, (cx + sgn * (HKNOB / 2 + 3), ky + 16), word, note, rgba(CREAM_SOFT), track=0.5, anchor=anc)
    # the mode chart
    for yy in range(46, 500, 9):
        d.ellipse([CHART_X - 22, yy, CHART_X - 20, yy + 2], fill=rgba(CREAM, 60))
    tracked(d, (CHART_X + 168, 30), "THE MODES", head, rgba(CREAM), track=4.0)
    item_f = font(FONT_SEMI, 15)
    sub_f = font(FONT_MED, 13)
    blocks = [(CHART_X, 58, CHART[0]), (CHART_X + 176, 58, CHART[1]), (CHART_X + 176, 58 + 22 + 10 * 19 + 26, CHART[2])]
    n = 0
    order = {}
    for i in range(len(CHOICES.get("Mode", []))):
        order[i] = i
    for bx, by, (title, sub, ink, rows) in blocks:
        tracked(d, (bx, by), title, mont(14, "Bold"), rgba(ink), track=2.0, anchor="lm")
        tracked(d, (bx, by + 17), sub, sub_f, rgba(CREAM_DIM), track=0.3, anchor="lm")
        for i, row in enumerate(rows):
            tracked(d, (bx, by + 40 + i * 19), row, item_f, rgba(CREAM_SOFT), track=0.6, anchor="lm")
            n += 1
    for xx in range(x0 + 26, x0 + w - 24, 9):
        d.ellipse([xx, 524, xx + 2, 526], fill=rgba(CREAM, 60))
    lines = ["Rock the TREADLE from the heel (your input) to the toe (the mode's interval). KICK jumps to the toe.",
             "CLASSIC tracks single notes; CHORDS splices for chords and whole mixes. QUANTIZE steps the sweep.",
             "MOTION (next page) moves the treadle for you in time with the MPC: waves, steps or a loop you play."]
    for i, t in enumerate(lines):
        tracked(d, (x0 + w / 2, 546 + i * 25), t, font(FONT_MED, 16), rgba(CREAM_SOFT), track=0.3)


def draw_pedal_tab():
    im = Image.new("RGBA", (W, HT), BG_BOT + (255,))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    draw_face(im)
    hidden_panel(im)
    return im


# ------------------------------------------------------------------------------------------------------------------
# The MOTION page
# ------------------------------------------------------------------------------------------------------------------
MOTION_COLS = [
    dict(title="MOVE", ink=MINT_INK,
         items=[("menu", "MOTION", "Motion", "who moves the treadle", None, "knob_hb.png"),
                ("menu", "RATE", "Rate", "in MPC time", None, "knob_hb.png"),
                ("menu", "SHAPE", "Shape", "the wave's shape", None, "knob_hb.png"),
                ("knob", "DEPTH", "Depth", "how far it reaches", ("0", "ALL"), "knob_hm.png")]),
    dict(title="LOOP", ink=BUTTER_INK,
         items=[("pill", "REC", "Rec", "record a treadle move", RED_LED, None),
                ("knob", "LENGTH", "Length", "steps, or bars of loop", ("1", "8"), "knob_hc.png"),
                ("knob", "TREADLE", "Treadle", "where the motion starts", ("HEEL", "TOE"), "knob_hm.png"),
                ("pill", "KICK", "Kick", "jump to the toe", BUTTER_LED, None)]),
    dict(title="STEPS 1-4", ink=MINT_INK,
         items=[("knob", "STEP %d" % (i + 1), "Step %d" % (i + 1), "", ("HEEL", "TOE"), "knob_hm.png") for i in range(4)]),
    dict(title="STEPS 5-8", ink=MINT_INK,
         items=[("knob", "STEP %d" % (i + 5), "Step %d" % (i + 5), "", ("HEEL", "TOE"), "knob_hm.png") for i in range(4)]),
]


def draw_motion_tab():
    im = Image.new("RGBA", (W, HT), BG_BOT + (255,))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    x0, y0, w, h = 8, FACE_Y, W - 16, FACE_H
    m = enclosure(im, x0, y0, w, h, HID_TOP, HID_BOT, radius=20, seed=31, edge=(12, 4, 18, 255), hl=(255, 230, 255, 40),
                  shadow=190, noise=1.4)
    _ = m
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0 + 8, y0 + 8, x0 + w - 9, y0 + h - 9], radius=14, outline=rgba(CREAM, 60), width=1)
    head = mont(17, "Bold")
    lab = mont(16, "Bold")
    note = font(FONT_SEMI, 15)
    for col, spec in enumerate(MOTION_COLS):
        cx = MCOLS[col]
        tracked(d, (cx, 30), spec["title"], head, rgba(spec["ink"]), track=4.0)
        for item, ty in enumerate(HID_TY):
            kind, name, param, cap, ends, strip = spec["items"][item]
            if cap:
                tracked(d, (cx, ty), cap, note, rgba(CREAM_DIM), track=0.6)
            if kind in ("knob", "menu"):
                ky = ty + 8 + HKNOB // 2
                tracked(d, (cx, ty + 73), name, lab, rgba(CREAM), track=0.8)
                if ends:
                    for sgn, word, anc in ((-1, ends[0], "rm"), (1, ends[1], "lm")):
                        tracked(d, (cx + sgn * (HKNOB / 2 + 3), ky + 16), word, note, rgba(CREAM_SOFT), track=0.5, anchor=anc)
    for dx in ((MCOLS[1] + MCOLS[2]) // 2 - 10, MINFO_X - 30):
        for yy in range(46, 600, 9):
            d.ellipse([dx - 1, yy, dx + 1, yy + 2], fill=rgba(CREAM, 60))
    # a strip of eight step bars printed behind the step columns' title, as a reminder of the order
    tracked(d, (MINFO_X + 140, 30), "HOW IT MOVES", head, rgba(CREAM), track=3.0)
    rows = [("OFF", "the treadle is yours alone"),
            ("WAVE", "a SHAPE rocks the treadle at the"),
            ("", "RATE, locked to the MPC's tempo"),
            ("STEPS", "the STEPS play in turn, one per"),
            ("", "RATE; LENGTH says how many"),
            ("LOOP", "turn REC on, rock TREADLE, turn"),
            ("", "REC off: your move plays back,"),
            ("", "LENGTH bars long, in time"),
            ("DEPTH", "how far over the treadle the"),
            ("", "motion reaches from TREADLE"),
            ("KICK", "still jumps to the toe on top")]
    f1, f2 = mont(13, "Bold"), font(FONT_MED, 16)
    for i, (a, b) in enumerate(rows):
        y = 66 + i * 26
        if a:
            tracked(d, (MINFO_X, y), a, f1, rgba(BUTTER_INK), track=1.4, anchor="lm")
        tracked(d, (MINFO_X + 64, y), b, f2, rgba(CREAM_SOFT), track=0.2, anchor="lm")
    tracked(d, (MINFO_X + 140, 380), "Stopped, the motion runs free at the", font(FONT_MED, 15), rgba(CREAM_DIM), track=0.2)
    tracked(d, (MINFO_X + 140, 400), "MPC's tempo; play, it follows the song.", font(FONT_MED, 15), rgba(CREAM_DIM), track=0.2)
    wm = wordmark(40, fill=CREAM, shadow=(20, 6, 30))
    im.alpha_composite(wm, (int(MINFO_X + 140 - wm.width / 2), 470))
    crate_mark(d, MINFO_X + 70, 572, 0.8, CREAM, HID_BOT)
    tracked(d, (MINFO_X + 160, 574), "GREASYCRATEZ", font(FONT_SEMI, 15), rgba(CREAM, 230), track=1.6)
    return im


# ------------------------------------------------------------------------------------------------------------------
# Widgets
# ------------------------------------------------------------------------------------------------------------------
def column_widgets(cols, xs):
    wg = []
    for col, spec in enumerate(cols):
        for item, ty in enumerate(HID_TY):
            kind, name, param, cap, ends, strip = spec["items"][item]
            cy = ty + 8 + HKNOB // 2
            if kind in ("knob", "menu"):
                wg.append(dict(kind="knob", param=param, cx=xs[col], cy=cy, size=HKNOB, strip=strip, pdy=HID_PDY,
                               vtag="a" if kind == "menu" else "l", cw=HCELL_W, menu=kind == "menu"))
            else:
                wg.append(dict(kind="pill", param=param, idx=1, n=1, x=xs[col] - HPILL_W // 2, y=cy - HPILL_H // 2 + 6,
                               w=HPILL_W, h=HPILL_H, img="pill_" + param.lower(), text=name, led=ends))
    return wg


def face_widgets():
    """PEDAL tab."""
    wg = []
    for p, ky, size, strip, name, ink in FACE_KNOBS:
        wg.append(dict(kind="knob", param=p, cx=LCX, cy=ky, size=size, strip=strip, pdy=KPDY,
                       vtag="a" if p in MENU_PARAMS else "l", menu=p in MENU_PARAMS))
    wg.append(dict(kind="treadle", param="Treadle", cx=TCX, cy=TR_TOP + TR_H // 2))
    wg.append(dict(kind="led", param="Engage", cx=LCX, cy=LED_Y, size=LEDS, strip="led_mint.png", frames=2))
    wg.append(dict(kind="led", param="Kick", cx=TCX, cy=LED_Y, size=LEDS, strip="led_butter.png", frames=2))
    wg.append(dict(kind="stomp", param="Engage", cx=LCX, cy=FS_Y, size=FS))
    wg.append(dict(kind="stomp", param="Kick", cx=TCX, cy=FS_Y, size=FS))
    return wg + column_widgets(HID_COLS, HCOLS)


def motion_widgets():
    return column_widgets(MOTION_COLS, MCOLS)


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
def vcolour(tag):
    return AMBER if tag == "a" else CREAM


def knob_cell_name(wd):
    return "knob_%s_%d_%d_%s_%d" % (wd["strip"].split(".")[0], wd["size"], wd["pdy"], wd["vtag"], wd.get("cw", CELL_W))


def knob_cell_def(wd):
    """Knob + value readout. The cell is the knob plus a value strip below it (the printed name is in the background).
    A choice knob opens the menu overlay, the rest the knob overlay."""
    size, pdy = wd["size"], wd["pdy"]
    w, h = wd.get("cw", CELL_W), size + pdy + VAL_H
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d 0 %d %d" % (kx, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(vcolour(wd["vtag"])), 17.0),
                      "%d %d %d %d" % ((w - PILL_W) // 2, size + pdy, PILL_W, VAL_H), "No", "Show", "Always")]
    return component_definition(acts("menu overlay" if wd.get("menu") else "knob overlay"), children, "00000000")


def treadle_cell_def():
    """The treadle: a film strip played by a vertical drag (push up = toe down), with its value under it."""
    w, h = TR_W, TR_H + TR_PDY + VAL_H
    children = [focus_child(w, h, MINT_LED),
                entry("knob", "Knob", knob_filmstrip_data("treadle.png", TR_FRAMES, drag="Vertical"),
                      "0 0 %d %d" % (TR_W, TR_H), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(MINT_INK), 17.0),
                      "%d %d %d %d" % ((w - TR_PILL) // 2, TR_H + TR_PDY, TR_PILL, VAL_H), "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        cw = wd.get("cw", CELL_W)
        return wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, wd["size"] + wd["pdy"] + VAL_H
    if k == "treadle":
        return TCX - TR_W // 2, TR_TOP, TR_W, TR_H + TR_PDY + VAL_H
    if k in ("stomp", "button", "led"):
        s = wd["size"]
        return wd["cx"] - s // 2, wd["cy"] - s // 2, s, s
    return wd["x"], wd["y"], wd["w"], wd["h"]


def children_for(widgets):
    ch = []
    for wd in widgets:
        p = wd["param"]
        remap = [("Data", H(p))]
        k = wd["kind"]
        x, y, w, h = widget_box(wd)
        if k == "knob":
            ch.append(entry(p, knob_cell_name(wd), obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
        elif k == "treadle":
            ch.append(entry(p, "treadle cell", obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
        elif k == "pill":
            ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", 1, 1),
                            "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
        elif k == "stomp":
            ch.append(entry(p, "Button", button_data("stomp_on.png", "stomp_off.png", 1, 1), "%d %d %d %d" % (x, y, w, h), "No",
                            "Hide", "Always", remap=remap))
        elif k == "led":
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                        ("numFrames", wd["frames"]), ("handleName", "Data"))
            ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
    return ch


def build_tui(cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff0e0812"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))
    tabs = [obj(("version", 1), ("tabName", "PEDAL"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], children_for(face_widgets()), bgc, bg_image="bg_pedal.png")),
                ("qlinkBoundsData", pedal_qrects())),
            obj(("version", 1), ("tabName", "MOTION"), ("fnKeyIndex", 1), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], children_for(motion_widgets()), bgc, bg_image="bg_motion.png")),
                ("qlinkBoundsData", motion_qrects()))]
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 2), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, ch in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(ch))))
    for n in BOOLS:
        if n not in CHOICES:
            replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


# Q-Link columns (one bank per column, Bank Direction "Column": each column read top to bottom)
PEDAL_QCOLS = [["Mode", "Mix", "Tone", "Engage"], ["Treadle", "Kick"],
               [it[2] for it in HID_COLS[0]["items"]], [it[2] for it in HID_COLS[1]["items"]]]
MOTION_QCOLS = [[it[2] for it in spec["items"]] for spec in MOTION_COLS]


def _frame_round(widgets, params):
    """A frame round the widgets of these parameters, the same gap on every side (the SDK validator's even-gap rule)."""
    boxes = [widget_box(wd) for wd in widgets if wd["param"] in params]
    l, t = min(b[0] for b in boxes), min(b[1] for b in boxes)
    r, btm = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
    return "%d %d %d %d" % (l - QGAP, t - QGAP, r - l + 2 * QGAP, btm - t + 2 * QGAP)


def pedal_qrects():
    wg = face_widgets()
    left = [w for w in wg if w.get("cx") == LCX]
    tread = [w for w in wg if w.get("cx") == TCX]
    outboard = [w for w in wg if widget_box(w)[0] > HID_X]
    return ([_frame_round(left, PEDAL_QCOLS[0]), _frame_round(tread, PEDAL_QCOLS[1])]
            + [_frame_round(outboard, c) for c in PEDAL_QCOLS[2:]])


def motion_qrects():
    wg = motion_widgets()
    return [_frame_round(wg, c) for c in MOTION_QCOLS]


def build_qlinks():
    def qmap_cols(cols):
        """Column c of the 4 x 4 grid, read top to bottom (Q-Links 13, 9, 5, 1 for the first)."""
        m = {}
        for c, params in enumerate(cols):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(PEDAL_QCOLS))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(MOTION_QCOLS))),
               obj(("Tab", 3), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap_cols(bent_spec.qlink_columns(bent_spec.SPEC))))]
    prog = qmap_cols([["Treadle", "Mode", "Mix", "Kick"], ["Rise", "Fall", "Curve", "Quantize"],
                      ["Engine", "Tone", "Heel", "Toe"], ["Motion", "Rate", "Depth", "Level"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 0.833, "Treadle": 82, "Mode": 1, "Engine": 1, "Mix": 127, "Rise": 0.246, "Fall": 0.289, "Curve": 0,
        "Quantize": 0, "Heel": 0.6, "Toe": 0.8, "Tone": 0.8, "Kick": 0, "Engage": 1, "Motion": 1, "Rate": 7, "Shape": 0,
        "Depth": 1.0, "Rec": 0, "Length": 1.0, "Step 1": 0, "Step 2": 32, "Step 3": 64, "Step 4": 96, "Step 5": 127,
        "Step 6": 96, "Step 7": 64, "Step 8": 32}
NORMALISED = {"Level", "Rise", "Fall", "Heel", "Toe", "Tone", "Depth", "Length"}
DEMO_TEXT = {"Level": "+0.0 dB", "Treadle": "82 (+7.7 st)", "Mix": "100 %", "Rise": "60 ms", "Fall": "90 ms",
             "Heel": "+0 st", "Toe": "+12 st", "Tone": "11.0 kHz", "Depth": "100 %", "Length": "8"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS:
        return float(v)
    if p in NORMALISED:
        return float(v)
    return v / 127.0


def render_preview(bg, widgets, assets, qrects=()):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        x, y, w, h = widget_box(wd)
        txt = DEMO_TEXT.get(p) or (CHOICES[p][DEMO.get(p, 0)] if p in CHOICES else str(DEMO.get(p, "")))
        if k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            tracked(d, (wd["cx"], y + s + wd["pdy"] + VAL_H / 2), txt, vf, rgba(vcolour(wd["vtag"])), track=0.5)
        elif k == "treadle":
            fi = int(round(norm_of(p) * (TR_FRAMES - 1)))
            im.alpha_composite(frame(assets["treadle.png"], fi, TR_FRAMES), (x, y))
            tracked(d, (TCX, y + TR_H + TR_PDY + VAL_H / 2), txt, vf, rgba(MINT_INK), track=0.5)
        elif k == "pill":
            on = norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (x, y))
        elif k == "stomp":
            im.alpha_composite(assets["stomp_on.png" if norm_of(p) >= 0.5 else "stomp_off.png"], (x, y))
        elif k == "led":
            n = wd["frames"]
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * (n - 1))), n), (x, y))
    for qr in qrects:
        x, y, w, h = map(int, qr.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in MENU_PARAMS:
            if not p.get("choices"):
                sys.exit('make_skin: "%s" should list its choices in params.json' % p["name"])
            CHOICES[p["name"]] = list(p["choices"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_mode.png", knob_strip(MODE_K, BUTTER_BASE, BUTTER_LIT, pointer=CREAM_POINTER))
    save("knob_mint.png", knob_strip(KNOB_M, MINT_BASE, MINT_LIT))
    save("knob_hm.png", knob_strip(HKNOB, MINT_BASE, MINT_LIT))
    save("knob_hb.png", knob_strip(HKNOB, BUTTER_BASE, BUTTER_LIT, pointer=CREAM_POINTER))
    save("knob_hc.png", knob_strip(HKNOB, CREAM_BASE, CREAM_LIT, pointer=CREAM_POINTER))
    save("treadle.png", treadle_strip())
    save("stomp_off.png", stomp(FS))
    save("stomp_on.png", stomp(FS, pressed=True))
    save("led_mint.png", led_strip(LEDS, [None, MINT_LED]))
    save("led_butter.png", led_strip(LEDS, [None, BUTTER_LED]))
    for wd in motion_widgets():
        if wd["kind"] == "pill":
            save(wd["img"] + "_on.png", pill_button(wd["text"], True, wd["w"], wd["h"], CREAM, led=wd.get("led")))
            save(wd["img"] + "_off.png", pill_button(wd["text"], False, wd["w"], wd["h"], CREAM, led=wd.get("led")))

    def slot_img(wpx):
        big = Image.new("RGBA", (wpx * SS, VAL_H * SS), (0, 0, 0, 0))
        dd = ImageDraw.Draw(big)
        dd.rounded_rectangle([0, 0, wpx * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=(8, 2, 12, 150))
        dd.arc([0, 0, wpx * SS - 1, VAL_H * SS - 1], 195, 345, fill=(0, 0, 0, 110), width=SS)
        return downsample(big, wpx, VAL_H)

    def slots(bg, widgets):
        # Value slots are printed into the background (an Image widget under the value label was not drawn on the MPC)
        for wd in widgets:
            if wd["kind"] == "knob":
                x = wd["cx"] - PILL_W // 2
                y = wd["cy"] - wd["size"] // 2 + wd["size"] + wd["pdy"]
                bg.alpha_composite(slot_img(PILL_W), (x, y))
            elif wd["kind"] == "treadle":
                bg.alpha_composite(slot_img(TR_PILL), (TCX - TR_PILL // 2, TR_TOP + TR_H + TR_PDY))
        return bg

    bg_pedal = slots(draw_pedal_tab(), face_widgets())
    bg_pedal.convert("RGB").save(os.path.join(a.out, "bg_pedal.png"), optimize=True)
    bg_motion = slots(draw_motion_tab(), motion_widgets())
    bg_motion.convert("RGB").save(os.path.join(a.out, "bg_motion.png"), optimize=True)

    # BENT page: the circuit-bent board (tools/bent_board.py + tools/bent_spec.py)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in face_widgets() + motion_widgets():
        if wd["kind"] == "knob":
            cell_defs.setdefault(knob_cell_name(wd), knob_cell_def(wd))
    cell_defs["treadle cell"] = treadle_cell_def()
    tui = build_tui(cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        render_preview(bg_pedal, face_widgets(), assets, pedal_qrects()).convert("RGB").save(
            os.path.join(a.preview, "Swoopz - PEDAL.png"))
        render_preview(bg_pedal, face_widgets(), assets).convert("RGB").save(os.path.join(a.preview, "Swoopz - PEDAL (clean).png"))
        render_preview(bg_motion, motion_widgets(), assets, motion_qrects()).convert("RGB").save(
            os.path.join(a.preview, "Swoopz - MOTION.png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Swoopz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
