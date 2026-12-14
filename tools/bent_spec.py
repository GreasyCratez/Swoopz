"""bent_spec.py - Swoopz's BENT page: the treadle pitch pedal's DSP board after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Swoopz's board).

The board is a small pitch-shifting pedal: a DSP chip runs the two shifters out of a 32K SRAM, a microcontroller reads
the treadle pot and the mode encoder and tracks the pitch, a crystal clocks the DSP, a codec does the converters, a
damping cap smooths the treadle and an op-amp buffers the jacks. The bends:
  SAG      the treadle pot's carbon track worn through   -> the treadle sags back toward the heel and sticks
  SPRING   the treadle's damping cap pulled               -> the pitch overshoots and wobbles like a sprung foot
  SPLICE   an address line lifted on the SRAM             -> the shifter splices at the wrong spot: stutters, jumps
  CLOCK    a trimpot across the crystal                   -> the DSP's clock starved: the wet path aliases and crunches
  FLUTTER  a loose wiper on the treadle pot               -> the pitch flutters as if the foot were shaking
  SPIRAL   a bodge wire from the output to the input      -> the shifted voice feeds back: notes climb and spiral
  TRACKER  a jumper on the tracker's input                -> the pitch tracker slips: grains land off the period
  BEND     the toggle that switches all of it in (down = the stock pedal)
Cream soda solder mask, a slide whistle in the copper (mouthpiece, tube, plunger rod and ring), REV GC-80.

Q-Links in COLUMNS (the house direction): left column (bank 1) Sag, Spring, Splice, Clock; right column (bank 2)
Flutter, Spiral, Tracker, BEND. The two-column layout, the cream soda mask and the slide whistle are registered here at
import, so bent_board.py stays identical to the master.
"""

import bent_board as bb

# ---- Swoopz's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("cream soda", dict(sub=(58, 46, 18), pour=(152, 128, 62), hi=(172, 146, 74), hi2=(198, 172, 100),
                                       hatch=(190, 164, 92), panel=(34, 27, 10), line=(252, 246, 228),
                                       dim=(242, 234, 208), edge=(40, 31, 10), bevel=(178, 152, 82)))

_mascot_mask = bb.mascot_mask


def _whistle_mask(kind, x, y, s=1.0):
    """A slide whistle lying along the board: the mouthpiece and its window (left), the long tube with two bands, the
    plunger rod coming out of the right end and the finger ring on it; the air (gold) curling out of the window."""
    if kind != "slide whistle":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        a = T(cx, cy)
        bb._ell(d, a[0], a[1], rx * s, ry * s, fill)

    def rrect(x0, y0, x1, y1, r, fill=255):
        (ax, ay), (bx, by) = T(x0, y0), T(x1, y1)
        d.rounded_rectangle([bb.P(ax), bb.P(ay), bb.P(bx), bb.P(by)], radius=bb.P(r * s), fill=fill)

    rrect(0, 48, 54, 72, 10)                              # the mouthpiece, flattened
    rrect(40, 40, 232, 80, 18)                            # the tube
    rrect(52, 46, 70, 58, 2, 0)                           # its window (cut)
    for bx in (110, 196):                                 # two bands round the tube
        rrect(bx - 3, 36, bx + 3, 84, 2)
        rrect(bx - 1, 40, bx + 1, 80, 0, 0)
    rrect(232, 56, 316, 64, 3)                            # the plunger rod
    ell(334, 60, 22, 22)                                  # the finger ring
    ell(334, 60, 13, 13, 0)
    # the air leaving the window (gold): two curls that rise to the left
    extras.append(([T(62, 44), T(56, 30), T(40, 22), T(24, 26)], 1.8))
    extras.append(([T(66, 40), T(64, 20), T(50, 8), T(34, 6)], 1.4))
    for k in range(3):                                    # little notes of a rising swoop
        dots.append((T(118 + k * 34, 24 - k * 9)[0], T(118 + k * 34, 24 - k * 9)[1], 3.0 * s))
    return m, extras, dots


bb.mascot_mask = _whistle_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
DSP = (500, 100)         # the DSP chip: the two shifters
MCU = (500, 214)         # the microcontroller: treadle, encoder, pitch tracker
RAM = (720, 104)         # the 32K SRAM the shifters read from (SPLICE)
XTAL = (660, 214)        # the DSP's crystal (CLOCK)
CODEC = (720, 300)       # the converters
DAMP = (420, 334)        # the treadle's damping cap (SPRING): pulled, its legs in the air
OPA = (560, 350)         # the jack buffer op-amp
TPOT = (620, 252)        # the treadle pot's header (SAG)
TRK = (420, 214)         # TRACKER's jumper on the tracker input
WIP = (380, 430)         # the treadle pot's wiper (FLUTTER)
OUTP = (440, 500)        # the output pad (SPIRAL's bodge starts here)


def parts(d, lyr):
    _ = lyr
    bb.dip(d, DSP[0], DSP[1], 14, 140, 48, ["DSP", "PITCH"], print_size=14)
    bb.silk_text(d, (DSP[0] - 92, DSP[1] - 14), "U1", 14)
    bb.dip(d, MCU[0], MCU[1], 14, 120, 44, ["MCU", "TREADLE"], print_size=14)
    bb.silk_text(d, (MCU[0] - 82, MCU[1] - 14), "U2", 14)
    bb.dip(d, RAM[0], RAM[1], 8, 96, 40, ["SRAM", "32K"], print_size=13)
    bb.silk_text(d, (RAM[0] + 56, RAM[1] - 14), "U3", 14)
    bb.crystal(d, XTAL[0], XTAL[1], "24.576")
    bb.silk_text(d, (XTAL[0] - 30, XTAL[1] - 34), "Y1", 13)
    bb.dip(d, CODEC[0], CODEC[1], 8, 96, 40, ["CODEC"], print_size=13)
    bb.silk_text(d, (CODEC[0] + 56, CODEC[1] - 14), "U4", 14)
    bb.electrolytic(d, DAMP[0], DAMP[1], 16, "47u", col=(30, 60, 40))
    bb.silk_text(d, (DAMP[0] - 26, DAMP[1] - 40), "DAMP", 12)
    bb.dip(d, OPA[0], OPA[1], 8, 80, 36, ["OP-AMP"], print_size=12)
    bb.silk_text(d, (OPA[0] + 48, OPA[1] - 6), "U5", 13)
    bb.trimpot(d, TPOT[0], TPOT[1], 24, 30)
    bb.silk_text(d, (TPOT[0] - 22, TPOT[1] + 20), "TRDL", 12)
    bb.solder_joint(d, TRK[0], TRK[1], 6)
    bb.silk_text(d, (TRK[0] - 18, TRK[1] + 12), "TRK", 12)
    bb.solder_joint(d, WIP[0], WIP[1], 6)
    bb.silk_text(d, (WIP[0] - 18, WIP[1] + 12), "WIPER", 12)
    bb.solder_joint(d, OUTP[0], OUTP[1], 8)
    bb.silk_text(d, (OUTP[0] - 16, OUTP[1] + 14), "OUT", 12)
    bb.resistor(d, 780, 820, 440)
    bb.silk_text(d, (810, 456), "R7", 13)


def on_tape(d, lyr):
    _ = lyr
    # three film caps taped together by the codec: the tone filter's spares
    for x, label, col in ((640, "1n", (196, 120, 40)), (724, "4n7", (40, 60, 150)), (808, "10n", (200, 60, 50))):
        bb.film_box(d, x, 540, 46, 24, label, col)
        bb.leads(d, (x - 12, 552), (x - 16, 564), 2)
        bb.leads(d, (x + 12, 552), (x + 16, 564), 2)


PRODUCT = "Swoopz"
TABS = ["PEDAL", "MOTION", "BENT"]
ACTIVE = 2
DEMO = {"Sag": (0.3, "30 %"), "Spring": (0.45, "45 %"), "Splice": (0.0, "Off"), "Clock": (0.2, "20 %"),
        "Flutter": (0.25, "25 %"), "Spiral": (0.0, "Off"), "Tracker": (0.0, "Off"), "Bend": (1, "")}

SPEC = dict(
    mask="cream soda",
    title="SWOOPZ",
    rev="REV GC-80",
    mascot=("slide whistle", 500, 384, 0.95),
    seed=80,
    top=[
        dict(kind="knob", param="Sag", name="Sag", pad_dx=LPAD, to=(TPOT[0] - 16, TPOT[1] + 6),
             path=bb.route_hv(lpad(0), (TPOT[0] - 16, TPOT[1] + 6))),
        dict(kind="knob", param="Spring", name="Spring", pad_dx=LPAD, to=(DAMP[0] - 10, DAMP[1] + 18),
             path=bb.route_hv(lpad(1), (DAMP[0] - 10, DAMP[1] + 18))),
        dict(kind="knob", param="Splice", name="Splice", pad_dx=LPAD, to=(RAM[0] - 40, RAM[1] + 26),
             path=bb.route_hv(lpad(2), (RAM[0] - 40, RAM[1] + 26))),
        dict(kind="knob", param="Clock", name="Clock", pad_dx=LPAD, to=(XTAL[0] - 34, XTAL[1] + 14),
             path=bb.route_hv(lpad(3), (XTAL[0] - 34, XTAL[1] + 14))),
    ],
    bottom=[
        dict(kind="knob", param="Flutter", name="Flutter", pad_dx=RPAD, to=(WIP[0] + 8, WIP[1] - 8),
             path=bb.route_hv(rpad(0), (WIP[0] + 8, WIP[1] - 8))),
        dict(kind="knob", param="Spiral", name="Spiral", pad_dx=RPAD, to=(OUTP[0] + 14, OUTP[1] - 14),
             path=bb.route_hv(rpad(1), (OUTP[0] + 14, OUTP[1] - 14))),
        dict(kind="knob", param="Tracker", name="Tracker", pad_dx=RPAD, to=(MCU[0] + 66, MCU[1] + 10),
             path=bb.route_hv(rpad(2), (MCU[0] + 66, MCU[1] + 10))),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(DSP[0] + 72, DSP[1]), (RAM[0] - 50, RAM[1])],                                  # DSP -> SRAM
        [(MCU[0] + 62, MCU[1] - 8), (600, MCU[1] - 8), (600, DSP[1] + 14), (DSP[0] + 72, DSP[1] + 14)],   # MCU -> DSP
        [(XTAL[0] - 30, XTAL[1]), (MCU[0] + 62, MCU[1] + 8)],                            # crystal -> MCU / DSP clock
        [(CODEC[0] - 50, CODEC[1]), (640, CODEC[1]), (640, TPOT[1] + 20)],               # codec -> treadle header
        [(OPA[0] + 42, OPA[1]), (CODEC[0] - 50, CODEC[1] + 12)],                          # op-amp -> codec
        [(DSP[0] - 72, DSP[1] + 8), (420, DSP[1] + 8), (420, MCU[1] - 8), (MCU[0] - 62, MCU[1] - 8)],   # chain
    ],
    parts=parts,
    tape=[(724, 544, 262, 46, 0.8, 64), (DAMP[0] + 10, DAMP[1] + 26, 80, 24, -4.0, 18)],
    on_tape=on_tape,
    wires=[
        ((OUTP[0] + 8, OUTP[1] + 4), (520, 470), (560, 140), (DSP[0] + 40, DSP[1] + 26), (226, 60, 60)),   # SPIRAL: out -> in
        ((TRK[0] + 4, TRK[1] + 4), (380, 280), (360, 330), (DAMP[0] - 12, DAMP[1] + 6), (240, 200, 40)),   # TRACKER jumper
        ((XTAL[0] + 20, XTAL[1] + 14), (700, 250), (690, 270), (CODEC[0] - 30, CODEC[1] - 20), (236, 236, 236)),   # CLOCK
    ],
    leads=[],
    glue=[(TPOT[0], TPOT[1] + 2, 30, 24)],
    kapton=[(RAM[0] - 30, RAM[1] + 34, 56, 14, 6, 21)],
    notes=[
        (640, 40, "address line lifted", 19, -2),
        (452, 258, "pot worn through", 19, 3),
        (468, 466, "out fed to in", 19, -3),
        (780, 196, "clock starved", 19, 3),
        (336, 160, "tracker slips", 19, -2),
        (336, 384, "damper pulled", 19, -3),
        (336, 468, "wiper wobbles", 19, 2),
        (866, 566, "flip it", 20, -5),
    ],
    arrows=[[(904, 578), (926, 568), (950, 556)]],
    skulls=[(1150, 120, 10)],
    stars=[(372, 52), (944, 440)],
    tag=(856, 330),
    legend=(360, 570),
)
