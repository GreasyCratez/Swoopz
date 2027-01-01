#!/usr/bin/env python3
"""Swoopz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

0.2.0: the pedal as a 3D object, after the treadle-pitch pedals it is modelled on (handbook
references/pedal-3d-process.md, the route of Junkz 0.2.0 and Howlz 0.2.0). tools/chassis/pedal.png is a path-traced
colour plate of our own model (tools/render_pedal.py, Blender; the prints are tools/face_paint.py): a lacquer-red box
with a long black rocking TREADLE in a pocket, a 13-lamp pitch ladder, the MODE / MIX / TONE knobs, a chrome KICK mini
toggle, the ENGAGE lamp and a chrome footswitch, the Greasy.wtf mark where the maker's mark stands. The plate,
anchors.json and the rendered parts are checked in, so this script needs only Pillow and numpy. Live on the pedal: the
treadle (33 rendered frames, rocked by the TREADLE value or a vertical drag), the ladder (lit from the heel up to the
treadle), three knob pointers (film strips in the plate's perspective), the KICK toggle (two rendered positions), the
ENGAGE lamp and the footswitch.

The CONTROL DECK on the right holds the Q-Link columns, the same four columns in the same order as 0.1.0 (so
Q-Links.json is byte-identical). PEDAL (fnKey 0): A Mode / Mix / Tone / Engage, B Treadle / Kick, C Rise / Fall / Curve /
Quantize, D Engine / Heel / Toe / Level, and the mode chart on a card. MOTION (fnKey 1): A Motion / Rate / Shape / Depth,
B Rec / Length / Treadle / Kick, C Step 1-4, D Step 5-8; the same pedal on the left, so the treadle rocks while the
motion plays. BENT (fnKey 2): tools/bent_board.py + tools/bent_spec.py, untouched.

0.2.1: PEDAL and MOTION lie on the butcher-block desk (tools/chassis/desk.png, tools/desk_wood.py) with wood showing
round the deck; the pedal is at 95 %. The treadle frames are baked transparent and laid over the desk. BENT is untouched.

No maker name, logo, product name or copied artwork anywhere.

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
    centre across the rim (the pointer's colour is a parameter: dark on the cream knobs, cream on the dark ones). Height map style: every pixel gets a shade from the light, then a colour from the shade."""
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




def toggle_disc(big, c, pos, cy=None, vertical=False):
    """Mini toggle from above: knurled ring nut, hex nut, bushing, chrome bat (pos -1 / 0 / 1; vertical: +1 = up)."""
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
    tip = (c, cy - pos * big * 0.27) if vertical else (c + pos * big * 0.27, cy)
    if pos:
        for k in range(16, 0, -1):
            t = k / 16
            w_ = big * (0.06 + 0.035 * (1 - t))
            px_ = c + (tip[0] - c) * t
            py_ = cy + (tip[1] - cy) * t
            col = mix((252, 252, 252), (120, 120, 128), 0.2 + 0.55 * (1 - t))
            d.ellipse([px_ - w_, py_ - w_, px_ + w_, py_ + w_], fill=rgba(col))
    ball = metal(big, tip[0], tip[1], big * (0.095 if pos else 0.125), base=200, amp=50, lobes=1, rot=-135, spin=False)
    im = Image.alpha_composite(im, ball)
    return glaze(im, "ellipse", [tip[0] - big * 0.05, tip[1] - big * 0.065, tip[0] + big * 0.0, tip[1] - big * 0.02], (255, 255, 255, 210))





def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))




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



# ------------------------------------------------------------------------------------------------------------------
# Palette: the pedal's own (red lacquer, cream print, black deck, red lamps)
# ------------------------------------------------------------------------------------------------------------------
W, HT = 1280, 628
SS = 4
PS = 3
INK = (20, 20, 22)
SILVER = (220, 222, 226)
SILVER_DIM = (150, 152, 158)
RED = (240, 84, 72)                       # titles on the black deck (the box's lacquer, lifted to read on black)
LACQUER = (172, 24, 32)
CREAM = (238, 228, 208)
VALUE = (236, 238, 242)
ALU = (192, 194, 196)
KNOB_BASE, KNOB_LIT = (30, 30, 32), (112, 112, 118)

CHASSIS = os.path.join(HERE, "chassis")
with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)
FACE_S = {"Mode": 76, "Mix": 62, "Tone": 62}   # a face knob's film strip cell (pointer only)

# The deck: right of the pedal
MARGIN = 26                               # wood showing round the deck
GAP = 22                                  # wood between the pedal and the deck


def _pedal_right():
    """The pedal's right-most solid pixel on the screen (its side jack), read off the plate."""
    a = np.asarray(Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA"))[..., 3]
    return int(np.where((a > 200).any(axis=0))[0].max())


PX, PY = _pedal_right() + GAP, MARGIN
PW, PH = 1280 - MARGIN - PX, 628 - 2 * MARGIN
COL_X0, COL_PITCH = PX + 18, 143          # Q-Link frames 136 wide, 7 apart
CELL_W = 124
QPAD = 6
CARD = (COL_X0 + 4 * COL_PITCH - 2, PY + 22, PX + PW - 14 - (COL_X0 + 4 * COL_PITCH - 2), PH - 44)
# Four rows on both decks
ROWS, CELL_H, KNOB = tuple(MARGIN + 80 + 113 * i for i in range(4)), 108, 56
NAME_Y, VAL_Y = 70, 82
VAL_W, VAL_H = 112, 24


def font(path, size):
    return ImageFont.truetype(path, int(round(size)))


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def grid(w, h):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return xx + 0.5, yy + 0.5


def to_img(rgb, alpha=None):
    a = np.clip(rgb, 0, 255).astype(np.uint8)
    if alpha is None:
        return Image.fromarray(a, "RGB")
    return Image.fromarray(np.dstack([a, (np.clip(alpha, 0, 1) * 255).astype(np.uint8)]), "RGBA")


def value_noise(w, h, cell, rng, sx=1.0):
    cw = max(1, int(cell * sx))
    small = rng.random((h // cell + 3, w // cw + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cw, h + 2 * cell), Image.BICUBIC)
    return np.asarray(im.crop((cw, cell, cw + w, cell + h)), np.float32) / 255.0


class Print:
    """Everything printed on the deck, drawn at 3x and reduced."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.im = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
        self.d = ImageDraw.Draw(self.im)

    def text(self, xy, s, size, fill=SILVER, track=1.0, anchor="mm", path=FONT_SEMI):
        return tracked(self.d, (xy[0] * PS, xy[1] * PS), s, font(path, size * PS), rgba(fill), track * PS, anchor) / PS

    def line(self, pts, width=2.0, fill=SILVER):
        self.d.line([(x * PS, y * PS) for x, y in pts], fill=rgba(fill), width=max(1, int(round(width * PS))))

    def rect(self, box, fill=SILVER, radius=0.0, outline=None, width=1.0):
        b = [v * PS for v in box]
        if outline is not None:
            self.d.rounded_rectangle(b, radius=radius * PS, outline=rgba(outline), width=max(1, int(round(width * PS))))
        else:
            self.d.rounded_rectangle(b, radius=radius * PS, fill=rgba(fill))

    def flat(self):
        return downsample(self.im, self.w, self.h)


def deck_panel(w, h, seed=9):
    """The deck: a black screen-printed plate like the pedal's black fields, a faint brush in the paint, a silver
    double frame and four screws."""
    rng = np.random.default_rng(seed)
    v = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    lum = 1.0 + 0.10 * (value_noise(w, h, 1, rng, sx=60.0) - 0.5) + 0.12 * (value_noise(w, h, 80, rng) - 0.5) - 0.18 * v
    col = np.array(INK, np.float32)[None, None, :] * lum[..., None] + np.array([6.0, 6.0, 7.0])
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=16, fill=255)
    im = to_img(col).convert("RGBA")
    im.putalpha(m)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([1, 1, w - 2, h - 2], radius=15, outline=(70, 72, 76, 255), width=2)
    d.rounded_rectangle([9, 9, w - 10, h - 10], radius=11, outline=rgba(SILVER_DIM), width=2)
    d.rounded_rectangle([14, 14, w - 15, h - 15], radius=8, outline=rgba(SILVER_DIM, 120), width=1)
    return im


def screw(size):
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.46, base=150, amp=60, lobes=1, rot=-135, spin=False))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.46, c - big * 0.46, c + big * 0.46, c + big * 0.46], outline=(40, 40, 44, 255), width=SS)
    for a in (35, 125):
        t = math.radians(a)
        d.line([(c - math.cos(t) * big * 0.30, c - math.sin(t) * big * 0.30), (c + math.cos(t) * big * 0.30, c + math.sin(t) * big * 0.30)],
               fill=(36, 36, 40, 255), width=int(big * 0.09))
    return downsample(im, size, size)


def alu_card(w, h, seed=31):
    """A brushed aluminium card (the pedal's metal) with a black hairline frame."""
    rng = np.random.default_rng(seed)
    s = value_noise(w, h, 1, rng, sx=70.0) - 0.5
    v = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    lum = 1.0 + 0.09 * s + 0.06 * (value_noise(w, h, 60, rng) - 0.5) - 0.06 * v
    col = np.array(ALU, np.float32)[None, None, :] * lum[..., None]
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=10, fill=255)
    im = to_img(col).convert("RGBA")
    im.putalpha(m)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([6, 6, w - 7, h - 7], radius=7, outline=rgba(INK), width=2)
    return im


def value_slot(w, h):
    """The window a live value sits in: a recessed black slot with a silver lower lip."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=5 * SS, fill=(6, 6, 7, 255), outline=(90, 92, 98, 255), width=SS)
    d.line([(6 * SS, h * SS - 2 * SS), (w * SS - 6 * SS, h * SS - 2 * SS)], fill=(150, 152, 158, 120), width=SS)
    d.line([(6 * SS, 2 * SS), (w * SS - 6 * SS, 2 * SS)], fill=(0, 0, 0, 200), width=SS * 2)
    return downsample(big, w, h)



# ------------------------------------------------------------------------------------------------------------------
# Live parts on the rendered pedal (positions from tools/chassis/anchors.json)
# ------------------------------------------------------------------------------------------------------------------
# per knob: the pointer's span on the top (share of the anchor radius), how far down the side it runs (in anchor radii)
POINTER = {"Mode": (0.10, 0.88, 1.40), "Mix": (0.12, 0.86, 1.60), "Tone": (0.12, 0.86, 1.60)}
FACE_KNOBS = ["Mode", "Mix", "Tone"]


def face_origin(name):
    c = ANCH["knobs"][name]["c"]
    s = FACE_S[name]
    return int(round(c[0] - s / 2.0)), int(round(c[1] - s / 2.0 + 6))


def face_pointer_strip(name, frames=127, sweep=300.0):
    """The white line on a rendered knob: along its top, then down its side where that side faces the camera. The
    knob's plane comes from projected points, so the line turns in the plate's own perspective."""
    a_ = ANCH["knobs"][name]
    c = np.array(a_["c"])
    ex, ey, ez = np.array(a_["ex"]) - c, np.array(a_["ey"]) - c, np.array(a_["ez"]) - c
    ox, oy = face_origin(name)
    r0, r1, drop = POINTER[name]
    fs = FACE_S[name]
    strip = Image.new("RGBA", (fs, fs * frames), (0, 0, 0, 0))
    white = (248, 248, 246, 255)

    def px(rho, ang, down=0.0):
        v = c + ex * (rho * math.sin(ang)) + ey * (rho * math.cos(ang)) + ez * down
        return ((v[0] - ox) * SS, (v[1] - oy) * SS)

    wd = (3.2 if name == "Mode" else 2.6) * SS
    for fi in range(frames):
        ang = math.radians(-sweep / 2 + sweep * fi / (frames - 1))
        im = Image.new("RGBA", (fs * SS, fs * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        top = [px(r0, ang), px(r1, ang)]
        d.line(top, fill=white, width=int(wd))
        for q in top:
            d.ellipse([q[0] - wd / 2, q[1] - wd / 2, q[0] + wd / 2, q[1] + wd / 2], fill=white)
        facing = -math.cos(ang)
        if facing > 0.02:
            al = int(255 * min(1.0, facing / 0.30))
            side = [px(1.0, ang, 0.06), px(1.02, ang, drop * 0.4), px(1.02, ang, drop)]
            lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ImageDraw.Draw(lay).line(side, fill=(206, 206, 204, al), width=int(wd * 0.85), joint="curve")
            im.alpha_composite(lay)
        strip.paste(downsample(im, fs, fs), (0, fi * fs))
    return strip


def edge_feather(im, feather=6.0):
    """Feather a rendered patch's outer pixels into the plate under it."""
    im = im.convert("RGBA")
    w, h = im.size
    xx, yy = grid(w, h)
    edge = np.minimum(np.minimum(xx, w - xx), np.minimum(yy, h - yy))
    im.putalpha(Image.fromarray((np.clip((edge - 1.0) / feather, 0, 1) * 255).astype(np.uint8), "L"))
    return im


def toggle_patch(pos):
    x0, y0, w, h = ANCH["toggles"]["Kick"]["patch"]
    im = Image.open(os.path.join(CHASSIS, "tog_kick_%d.png" % pos)).convert("RGBA")
    if im.size != (w, h):
        raise ValueError("tog_kick_%d.png is %s, anchors.json says %s" % (pos, im.size, (w, h)))
    return edge_feather(im)


TR_FRAMES = ANCH["treadle"]["frames"]


def treadle_strip():
    """The TREADLE film strip: the rendered treadle rocked from heel-down (frame 0) to toe-down (the last), each frame a
    patch of whole screen pixels feathered into the plate. Colours are reduced to 256 so the strip stays small."""
    x0, y0, w, h = ANCH["treadle"]["patch"]
    strip = Image.new("RGBA", (w, h * TR_FRAMES), (0, 0, 0, 0))
    under = desk().crop((x0, y0, x0 + w, y0 + h))
    for i in range(TR_FRAMES):
        fr = Image.open(os.path.join(CHASSIS, "tread_%02d.png" % i)).convert("RGBA")
        if fr.size != (w, h):
            raise ValueError("tread_%02d.png is %s, anchors.json says %s" % (i, fr.size, (w, h)))
        im = under.copy()
        im.alpha_composite(fr)                   # the same desk as the page under the frame's clear and shadowed pixels
        im = im.convert("RGB")
        q = im.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).convert("RGB")
        strip.paste(edge_feather(q, 8.0), (0, i * h))
    return strip


def ladder_box():
    pts = ANCH["ladder"]
    r = ANCH["led_r"]
    pad = int(r * 3.4)
    x0 = int(min(p[0] for p in pts)) - pad
    y0 = int(min(p[1] for p in pts)) - pad
    x1 = int(max(p[0] for p in pts)) + pad
    y1 = int(max(p[1] for p in pts)) + pad
    return x0, y0, x1 - x0, y1 - y0


def lamp(draw_img, cx, cy, r, heat, glow=1.0):
    """A lit red lens (and its halo) at cx, cy on a SS-scaled image."""
    glo = Image.new("RGBA", draw_img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glo).ellipse([cx - r * 2.3, cy - r * 2.3, cx + r * 2.3, cy + r * 2.3], fill=(255, 44, 32, int(125 * heat * glow)))
    draw_img.alpha_composite(glo.filter(ImageFilter.GaussianBlur(r * 0.9)))
    d = ImageDraw.Draw(draw_img)
    d.ellipse([cx - r, cy - r * 0.94, cx + r, cy + r * 0.94], fill=rgba(mix((196, 18, 18), (255, 60, 44), heat)))
    d.ellipse([cx - r * 0.56, cy - r * 0.5, cx + r * 0.56, cy + r * 0.5], fill=rgba(mix((255, 110, 90), (255, 220, 200), heat)))
    d.ellipse([cx - r * 0.55, cy - r * 0.64, cx - r * 0.05, cy - r * 0.24], fill=(255, 255, 255, 150))


LADDER_FRAMES = 13


def ladder_strip():
    """The pitch ladder as a film strip: frame n lights lamps 0..n counted from the heel (bottom) up, the top one hottest."""
    x0, y0, w, h = ladder_box()
    r = ANCH["led_r"] * SS
    strip = Image.new("RGBA", (w, h * LADDER_FRAMES), (0, 0, 0, 0))
    pts = list(reversed(ANCH["ladder"]))            # heel (bottom) first
    for n in range(LADDER_FRAMES):
        big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
        for i, (px_, py_) in enumerate(pts):
            if i <= n:
                lamp(big, (px_ - x0) * SS, (py_ - y0) * SS, r, 1.0 if i == n else 0.62, 1.0 if i == n else 0.7)
        strip.paste(downsample(big, w, h), (0, n * h))
    return strip


def engage_box():
    lc = ANCH["engage_lamp"]["c"]
    r = int(ANCH["engage_lamp"]["r"] * 3.6)
    return int(lc[0]) - r, int(lc[1]) - r, 2 * r, 2 * r


def engage_img(on):
    x0, y0, w, h = engage_box()
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if not on:
        return im
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    lc = ANCH["engage_lamp"]
    lamp(big, (lc["c"][0] - x0) * SS, (lc["c"][1] - y0) * SS, lc["r"] * SS, 1.0)
    return downsample(big, w, h)


def fs_box():
    f = ANCH["footswitch"]
    x0, x1 = int(f["left"][0]) - 2, int(f["right"][0]) + 3
    y0, y1 = int(f["top"][1]) - 2, int(f["bottom"][1]) + 3
    return x0, y0, x1 - x0, y1 - y0


# ------------------------------------------------------------------------------------------------------------------
# Deck hardware
# ------------------------------------------------------------------------------------------------------------------
STATE = {"Engage": ("ENGAGED", "BYPASSED"), "Kick": ("TOE", "OFF"), "Rec": ("RECORD", "OFF")}


def switch_img(param, on, ch):
    """A deck switch cell: the hardware seen from above, its state printed in a value slot under the printed name."""
    im = Image.new("RGBA", (CELL_W, ch), (0, 0, 0, 0))
    if param == "Engage":
        im.alpha_composite(stomp(54, pressed=on), ((CELL_W - 54) // 2, 2))
    else:
        big = 52 * SS
        t = downsample(toggle_disc(big, big / 2, 1 if on else -1, vertical=True), 52, 52)
        im.alpha_composite(t, ((CELL_W - 52) // 2, 4))
    slot = value_slot(VAL_W, VAL_H)
    im.alpha_composite(slot, ((CELL_W - VAL_W) // 2, VAL_Y))
    p = Print(CELL_W, ch)
    word = STATE[param][0 if on else 1]
    col = (255, 96, 80) if on else SILVER_DIM
    p.text((CELL_W / 2, VAL_Y + VAL_H / 2), word, 17, col, track=1.2, path=FONT_SEMI)
    im.alpha_composite(p.flat())
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
PEDAL_QCOLS = [["Mode", "Mix", "Tone", "Engage"], ["Treadle", "Kick"], ["Rise", "Fall", "Curve", "Quantize"],
               ["Engine", "Heel", "Toe", "Level"]]
MOTION_QCOLS = [["Motion", "Rate", "Shape", "Depth"], ["Rec", "Length", "Treadle", "Kick"],
                ["Step 1", "Step 2", "Step 3", "Step 4"], ["Step 5", "Step 6", "Step 7", "Step 8"]]
PEDAL_TITLES = ("VOICE", "TREADLE", "SWOOP", "RANGE")
MOTION_TITLES = ("MOVE", "LOOP", "STEPS 1-4", "STEPS 5-8")
NAMES = {"Mode": "MODE", "Mix": "MIX", "Tone": "TONE", "Engage": "ENGAGE", "Treadle": "TREADLE", "Kick": "KICK",
         "Rise": "RISE", "Fall": "FALL", "Curve": "CURVE", "Quantize": "QUANTIZE", "Engine": "ENGINE", "Heel": "HEEL",
         "Toe": "TOE", "Level": "LEVEL", "Motion": "MOTION", "Rate": "RATE", "Shape": "SHAPE", "Depth": "DEPTH",
         "Rec": "REC", "Length": "LENGTH"}
for _i in range(8):
    NAMES["Step %d" % (_i + 1)] = "STEP %d" % (_i + 1)


def col_x(c):
    return COL_X0 + c * COL_PITCH + QPAD + (COL_PITCH - 10 - 2 * QPAD - CELL_W) // 2


def deck_widgets(cols):
    wg = []
    for c, params in enumerate(cols):
        for r, p in enumerate(params):
            x, y = col_x(c), ROWS[r]
            if p in STATE:
                wg.append(dict(kind="button", param=p, x=x, y=y, cw=CELL_W, ch=CELL_H, on="deck_%s_on.png" % p.lower(),
                               off="deck_%s_off.png" % p.lower(), tag="deck", col=c))
            else:
                wg.append(dict(kind="knob", param=p, x=x, y=y, cw=CELL_W, ch=CELL_H, kx=(CELL_W - KNOB) // 2, ky=2, size=KNOB,
                               strip="knob_deck.png", val_y=VAL_Y, name_y=NAME_Y, col=c))
    return wg


def face_widgets():
    wg = []
    x0, y0, w, h = ANCH["toggles"]["Kick"]["patch"]
    wg.append(dict(kind="button", param="Kick", x=x0, y=y0, cw=w, ch=h, on="tog_kick_on.png", off="tog_kick_off.png", tag="toggle"))
    x0, y0, w, h = ANCH["treadle"]["patch"]
    wg.append(dict(kind="treadle", param="Treadle", x=x0, y=y0, cw=w, ch=h, strip="treadle.png"))
    for p in FACE_KNOBS:                                 # after the treadle: its patch overlaps nothing, but keep pointers on top
        x, y = face_origin(p)
        wg.append(dict(kind="face", param=p, x=x, y=y, cw=FACE_S[p], ch=FACE_S[p], strip="face_%s.png" % p.lower()))
    x, y, w, h = ladder_box()
    wg.append(dict(kind="ladder", param="Treadle", x=x, y=y, cw=w, ch=h, strip="ladder.png"))
    x, y, w, h = engage_box()
    wg.append(dict(kind="button", param="Engage", x=x, y=y, cw=w, ch=h, on="lamp_engage_on.png".replace("lamp_", "lit_"),
                   off="lit_engage_off.png", tag="lamp"))
    x, y, w, h = fs_box()
    wg.append(dict(kind="button", param="Engage", x=x, y=y, cw=w, ch=h, on="stomp_clear.png", off="stomp_clear.png", tag="footswitch"))
    return wg


def pedal_deck():
    return deck_widgets(PEDAL_QCOLS)


def motion_deck():
    return deck_widgets(MOTION_QCOLS)


def column_rects(deck):
    rects = []
    for c in sorted({wd["col"] for wd in deck}):
        boxes = [(wd["x"], wd["y"], wd["cw"], wd["ch"]) for wd in deck if wd["col"] == c]
        l = min(b[0] for b in boxes) - QPAD
        t = min(b[1] for b in boxes) - QPAD
        r = max(b[0] + b[2] for b in boxes) + QPAD
        btm = max(b[1] + b[3] for b in boxes) + QPAD
        rects.append("%d %d %d %d" % (l, t, r - l, btm - t))
    return rects


def pedal_qrects():
    return column_rects(pedal_deck())


def motion_qrects():
    return column_rects(motion_deck())


# ------------------------------------------------------------------------------------------------------------------
# The pages
# ------------------------------------------------------------------------------------------------------------------
CHART = [("SHIFT", "heel = input, toe = interval",
          ["2 OCT UP", "OCT UP", "5TH UP", "4TH UP", "2ND DOWN", "4TH DOWN", "5TH DOWN", "OCT DOWN", "2 OCT DOWN",
           "DIVE BOMB  -3 OCT", "OCT UP+DN  (HEEL > TOE)"]),
         ("HARMONY", "a voice glides",
          ["OCT DN > OCT UP", "5TH > 4TH DN", "4TH > 3RD DN", "5TH > b7 UP", "5TH > 6TH UP", "4TH > 5TH UP",
           "3RD > 4TH UP", "b3 > 3RD UP", "2ND > 3RD UP"]),
         ("DETUNE", "toe = the widest", ["LITE  8 CENTS", "DEEP  22 CENTS"]),
         ("CUSTOM", "you set heel and toe", [])]

PEDAL_NOTES = ["ROCK THE TREADLE", "heel = your input,", "toe = the mode's", "interval. KICK", "throws it to the", "toe at RISE speed,",
               "back at FALL speed."]
MOTION_CARD = [("H", "HOW IT MOVES"),
               ("R", ("OFF", "the treadle is yours")),
               ("R", ("WAVE", "a SHAPE rocks it at")),
               ("T", "the RATE, locked to the"),
               ("T", "MPC's tempo."),
               ("R", ("STEPS", "eight steps play in")),
               ("T", "turn, one per RATE;"),
               ("T", "LENGTH says how many."),
               ("R", ("LOOP", "turn REC on, rock")),
               ("T", "the TREADLE, turn REC"),
               ("T", "off: your move plays"),
               ("T", "back, LENGTH bars long."),
               ("R", ("DEPTH", "how far the motion")),
               ("T", "reaches from TREADLE."),
               ("R", ("KICK", "still jumps to the toe")),
               ("T", "on top of any of these."),
               ("G", ""),
               ("T", "Stopped, it free-runs at"),
               ("T", "the MPC's tempo; play,"),
               ("T", "it follows the song.")]


def card_chart(p):
    x0, y0, cw, ch = CARD
    y = y0 + 26
    p.text((x0 + 16, y), "THE MODES", 20, INK, track=1.4, anchor="lm", path=FONT_ARCHIVO)
    y += 24
    for title, sub, rows in CHART:
        p.text((x0 + 16, y), title, 15, (176, 24, 22), track=1.8, anchor="lm", path=FONT_ARCHIVO)
        p.text((x0 + cw - 14, y), sub, 13, INK, track=0.1, anchor="rm", path=FONT_MED)
        y += 17
        for row in rows:
            p.text((x0 + 18, y), row, 15, INK, track=0.35, anchor="lm", path=FONT_SEMI)
            y += 17
        y += 8


def card_print(p, lines):
    x0, y0, cw, ch = CARD
    y = y0 + 32
    for kind, t in lines:
        if kind == "H":
            p.text((x0 + 16, y), t, 20, INK, track=1.2, anchor="lm", path=FONT_ARCHIVO)
            y += 30
        elif kind == "R":
            a, b = t
            p.text((x0 + 16, y), a, 15, (176, 24, 22), track=1.2, anchor="lm", path=FONT_ARCHIVO)
            p.text((x0 + 16 + 64, y), b, 15, INK, track=0.2, anchor="lm", path=FONT_MED)
            y += 22
        elif kind == "T":
            p.text((x0 + 16 + 64, y), t, 15, INK, track=0.2, anchor="lm", path=FONT_MED)
            y += 21
        else:
            y += 10


def desk():
    """Behind everything: the butcher-block desk, lit like the pedal (tools/chassis/desk.png, render_pedal.py --desk)."""
    im = Image.open(os.path.join(CHASSIS, "desk.png")).convert("RGBA")
    if im.size != (W, HT):
        raise ValueError("tools/chassis/desk.png must be %dx%d" % (W, HT))
    return im


def lay_panel(im, pan, x, y):
    """Lay the deck on the desk: a tight contact shadow and a wider soft one, thrown right and down like the pedal's."""
    a = pan.getchannel("A")
    for dx, dy, blur, alpha in ((2, 3, 2.5, 150), (7, 10, 13, 115)):
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.paste((18, 10, 4, alpha), (x + dx, y + dy), a)
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(pan, (x, y))


def draw_page(sub):
    """sub 0: PEDAL deck, 1: MOTION deck. The same rendered pedal on the left of both."""
    plate = Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA")
    if plate.size != (W, HT):
        raise ValueError("tools/chassis/pedal.png must be %dx%d" % (W, HT))
    im = desk()
    im.alpha_composite(plate)                    # before the deck: its shadow must not dim the deck's labels
    lay_panel(im, deck_panel(PW, PH), PX, PY)
    x0, y0, cw, ch = CARD
    sh = Image.new("RGBA", (W, HT), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 3, y0 + 6, x0 + cw + 3, y0 + ch + 6], radius=10, fill=(0, 0, 0, 150))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)))
    im.alpha_composite(alu_card(cw, ch), (x0, y0))
    sc = screw(14)
    for sx, sy in ((PX + 20, PY + 20), (PX + PW - 20, PY + 20), (PX + 20, PY + PH - 20), (PX + PW - 20, PY + PH - 20)):
        im.alpha_composite(sc, (sx - 7, sy - 7))
    deck = pedal_deck() if sub == 0 else motion_deck()
    p = Print(W, HT)
    for wd in deck:
        if wd["kind"] == "knob":
            im.alpha_composite(value_slot(VAL_W, VAL_H), (wd["x"] + (CELL_W - VAL_W) // 2, wd["y"] + wd["val_y"]))
            name_y = wd["y"] + wd["name_y"]
        else:
            name_y = wd["y"] + NAME_Y
        p.text((wd["x"] + CELL_W / 2, name_y), NAMES[wd["param"]], 15, SILVER, track=1.2, path=FONT_ARCHIVO)
    title = "THE PEDAL" if sub == 0 else "MOTION"
    p.text((COL_X0 + 16, PY + 30), title, 26, SILVER, track=2.0, anchor="lm", path=FONT_ARCHIVO)
    p.text((COL_X0 + 4 * COL_PITCH - 14, PY + 32), "Q-LINK COLUMNS", 15, SILVER_DIM, track=1.8, anchor="rm", path=FONT_SEMI)
    p.line([(COL_X0 + 8, PY + 48), (COL_X0 + 4 * COL_PITCH - 14, PY + 48)], width=1.2, fill=SILVER_DIM)
    titles = PEDAL_TITLES if sub == 0 else MOTION_TITLES
    for c, t in enumerate(titles):
        p.text((col_x(c) + CELL_W / 2, PY + 63), t, 15, RED, track=1.8, path=FONT_SEMI)
    if sub == 0:
        cx = col_x(1) + CELL_W / 2
        for i, t in enumerate(PEDAL_NOTES):
            p.text((cx, ROWS[2] + 26 + i * 22), t, 15, SILVER_DIM if i else SILVER, track=0.9 if i else 1.4, path=FONT_SEMI)
        card_chart(p)
    else:
        card_print(p, MOTION_CARD)
    p.text((COL_X0 + 16, PY + PH - 29), "GREASYCRATEZ", 14, SILVER_DIM, track=2.6, anchor="lm", path=FONT_SEMI)
    im.alpha_composite(p.flat())
    return im


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
def knob_cell_name(wd):
    return "deck_%s_%d_%d" % (wd["strip"].split(".")[0], wd["ch"], wd["val_y"])


def knob_cell_def(wd):
    w, h = wd["cw"], wd["ch"]
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d %d %d %d" % (wd["kx"], wd["ky"], wd["size"], wd["size"]),
                      "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(VALUE), 17.0), "%d %d %d %d" % ((w - VAL_W) // 2, wd["val_y"] - 1, VAL_W, VAL_H),
                      "No", "Show", "Always")]
    overlay = "menu overlay" if wd["param"] in CHOICES else "knob overlay"
    return component_definition(acts(overlay), children, "00000000")


def face_def(wd):
    """A live knob on the pedal itself: the pointer film strip only (its value shows on the deck)."""
    w, h = wd["cw"], wd["ch"]
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "0 0 %d %d" % (w, h), "No", "Show", "Always")]
    overlay = "menu overlay" if wd["param"] in CHOICES else "knob overlay"
    return component_definition(acts(overlay), children, "00000000")


def treadle_def(wd):
    """The treadle: its rendered frames played by a vertical drag (push up = toe down)."""
    w, h = wd["cw"], wd["ch"]
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], TR_FRAMES, drag="Vertical"), "0 0 %d %d" % (w, h), "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def cell_name(wd):
    if wd["kind"] == "face":
        return "face_%s" % wd["strip"].split(".")[0]
    if wd["kind"] == "treadle":
        return "treadle cell"
    return knob_cell_name(wd)


def children_for(widgets, cell_defs):
    ch = []
    for wd in widgets:
        p = wd["param"]
        remap = [("Data", H(p))]
        bounds = "%d %d %d %d" % (wd["x"], wd["y"], wd["cw"], wd["ch"])
        if wd["kind"] == "button":
            ch.append(entry("%s %s" % (p, wd["tag"]), "Button", button_data(wd["on"], wd["off"], 1, 1), bounds, "No", "Hide", "Always",
                            remap=remap))
        elif wd["kind"] == "ladder":
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                        ("numFrames", LADDER_FRAMES), ("handleName", "Data"))
            ch.append(entry("Treadle ladder", "Image", strip, bounds, "No", "Hide", "Always", remap=remap))
        else:
            name = cell_name(wd)
            if name not in cell_defs:
                cell_defs[name] = {"knob": knob_cell_def, "face": face_def, "treadle": treadle_def}[wd["kind"]](wd)
            ch.append(entry(p + (" pedal" if wd["kind"] in ("face", "treadle") else ""), name, obj(("version", 1), ("handleName", "Data")),
                            bounds, "Yes", "Hide", "Always", remap=remap))
    return ch


def build_tui():
    cell_defs = {}
    bgc = "ff101012"
    pages = [("PEDAL", 0, 0, face_widgets() + pedal_deck(), "bg_pedal.png", pedal_qrects()),
             ("MOTION", 1, 0, face_widgets() + motion_deck(), "bg_motion.png", motion_qrects())]
    tabs = []
    for name, fk, sub, widgets, bg, rects in pages:
        ch = children_for(widgets, cell_defs)
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", sub),
                        ("componentDefinition", component_definition([], ch, "ff5e4330", bg_image=bg)),
                        ("qlinkBoundsData", rects)))
    defs = list(cell_defs.items())
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 2), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, chs in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(chs))))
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


# ------------------------------------------------------------------------------------------------------------------
# Previews: the defaults the plugin reports (build/params.json)
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 0.833, "Treadle": 82, "Mode": 1, "Engine": 1, "Mix": 127, "Rise": 0.246, "Fall": 0.289, "Curve": 0,
        "Quantize": 0, "Heel": 0.6, "Toe": 0.8, "Tone": 0.8, "Kick": 0, "Engage": 1, "Motion": 1, "Rate": 7, "Shape": 0,
        "Depth": 1.0, "Rec": 0, "Length": 1.0, "Step 1": 0, "Step 2": 32, "Step 3": 64, "Step 4": 96, "Step 5": 127,
        "Step 6": 96, "Step 7": 64, "Step 8": 32}
NORMALISED = {"Level", "Rise", "Fall", "Heel", "Toe", "Tone", "Depth", "Length"}
DEMO_TEXT = {"Level": "+0.0 dB", "Treadle": "82 (+7.7 st)", "Mix": "100 %", "Rise": "60 ms", "Fall": "90 ms",
             "Heel": "+0 st", "Toe": "+12 st", "Tone": "11.0 kHz", "Depth": "100 %", "Length": "8", "Step 1": "Heel",
             "Step 2": "25 %", "Step 3": "50 %", "Step 4": "75 %", "Step 5": "Toe", "Step 6": "75 %", "Step 7": "50 %",
             "Step 8": "25 %"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS or p in NORMALISED:
        return float(v)
    return v / 127.0


def render_preview(bg, widgets, assets, qrects=()):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 18)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k == "face":
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * 126)), 127), (wd["x"], wd["y"]))
        elif k == "treadle":
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * (TR_FRAMES - 1))), TR_FRAMES), (wd["x"], wd["y"]))
        elif k == "ladder":
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * (LADDER_FRAMES - 1))), LADDER_FRAMES), (wd["x"], wd["y"]))
        elif k == "knob":
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * 126)), 127), (wd["x"] + wd["kx"], wd["y"] + wd["ky"]))
            txt = DEMO_TEXT.get(p) or (CHOICES[p][DEMO.get(p, 0)] if p in CHOICES else str(DEMO.get(p, "")))
            tracked(d, (wd["x"] + wd["cw"] / 2.0, wd["y"] + wd["val_y"] + VAL_H / 2.0), txt, vf, rgba(VALUE), track=0.3)
        else:
            im.alpha_composite(assets[wd["on"] if norm_of(p) >= 0.5 else wd["off"]], (wd["x"], wd["y"]))
    for qr in qrects:
        x, y, w, h = map(int, qr.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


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

    for p in FACE_KNOBS:
        save("face_%s.png" % p.lower(), face_pointer_strip(p))
    save("tog_kick_off.png", toggle_patch(0))
    save("tog_kick_on.png", toggle_patch(1))
    save("treadle.png", treadle_strip())
    save("ladder.png", ladder_strip())
    save("lit_engage_on.png", engage_img(True))
    save("lit_engage_off.png", engage_img(False))
    x, y, w, h = fs_box()
    save("stomp_clear.png", Image.new("RGBA", (w, h), (0, 0, 0, 0)))
    save("knob_deck.png", knob_strip(KNOB, KNOB_BASE, KNOB_LIT))
    for p in STATE:
        save("deck_%s_on.png" % p.lower(), switch_img(p, True, CELL_H))
        save("deck_%s_off.png" % p.lower(), switch_img(p, False, CELL_H))
    bg_pedal = draw_page(0)
    bg_motion = draw_page(1)
    bg_pedal.convert("RGB").save(os.path.join(a.out, "bg_pedal.png"), optimize=True)
    bg_motion.convert("RGB").save(os.path.join(a.out, "bg_motion.png"), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_tui()) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")
    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        fw = face_widgets()
        render_preview(bg_pedal, fw + pedal_deck(), assets, pedal_qrects()).convert("RGB").save(os.path.join(a.preview, "Swoopz - PEDAL.png"))
        render_preview(bg_pedal, fw + pedal_deck(), assets).convert("RGB").save(os.path.join(a.preview, "Swoopz - PEDAL (clean).png"))
        render_preview(bg_motion, fw + motion_deck(), assets, motion_qrects()).convert("RGB").save(os.path.join(a.preview, "Swoopz - MOTION.png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Swoopz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
