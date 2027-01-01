# Swoopz: design notes

A treadle pitch pedal modelled on the **DigiTech Whammy** family (the 1989 original through the 5th generation of
2012, the DT and the Ricochet): an expression treadle that shifts your signal up or down by a set interval, with
harmony and detune modes. Asked for by the user on 2026-12-14 ("Can you make some Whammy pedal that is in the same
caliber of pedals that we have made. something unique and complex maybe? or just unique or just whimsicle and
popular. be creative."). Name **Swoopz** proposed by Claude, **not yet confirmed by the user**. uid `Swpz`, BENT
REV **GC-80** (cream soda mask, a slide whistle in the copper). Built on the Sitarz 0.1.0 shell (no threads, no host
calls, deferred prepare / reset on the audio thread, the staged-state handshake, `gc_preset_report.h`).

No maker or product name appears in the plugin's name, skin, programs or catalog text; only these notes name the
pedals, as the reference they are.

## Why this effect, and what overlaps

Checked 2026-12-14: the OpenMPC catalog, SampleMods (Knob FX and plugins) and the Z-Series FX pack it lists, and the
GreasyCratez repos.

* **Overlaps:** the Z-Series pack has bare pitch blocks ("PDL Pitch", "PDL MnPit": a target interval and a 0..100
  bend, a plain delay-line shifter) and one preset that sweeps an octave up. OpenMPC lists general pitch shifters,
  SampleMods a pitch-snap. In our own catalog TireFirez, Corruptz, Triadz (its "Whammy Sweep" program) and Tralalaz
  shift pitch.
* **New:** none of them is a treadle performer: no heel-to-toe interval modes with the harmony and detune families,
  no CLASSIC / CHORDS choice, no foot speed (RISE / FALL), no KICK, and nothing that rocks the treadle in time with
  the MPC (WAVE, STEPS, the LOOP recorder). That performance layer is the point of Swoopz.

Popular: the pedal has been in production in one form or another since 1989 and is a fixture on rock, metal and
hip-hop-sampled guitar records; the 5th generation was reviewed by Guitar World, MusicRadar and Sound On Sound.

## Sources

- The 5th-generation owner's manual (DigiTech, 2012), read at
  [manuals.plus](https://manuals.plus/m/1808569520f92d8ed047a9bfde7ff0405f03b72667150500c8f33b92da6bd9bb): the mode
  list, what heel and toe do in each mode family, the Classic / Chords switch, CC 11 for the treadle (0 = heel,
  127 = toe), true bypass. Reference only; nothing copied.
- Reviews: [Guitar World](https://www.guitarworld.com/gear/review-digitech-5th-generation-whammy-pedal),
  [MusicRadar](https://musicradar.com/reviews/guitars/digitech-whammy-5th-generation-562034),
  [Sound On Sound](https://www.soundonsound.com/reviews/digitech-whammy-5th-gen).
- The momentary footswitch with rise and fall times is the Ricochet's idea, done our way as KICK with RISE / FALL.
- **TONE3000**: not useful here. A pitch shifter is neither linear (an IR) nor a static nonlinearity (a NAM
  capture), so no capture can hold it.
- All DSP is original.

## What the manual says, and what we did with it

| Pedal | Manual | Swoopz |
|---|---|---|
| Treadle | heel up = no effect, toe down = the full effect; CC 11, 0..127 | TREADLE 0..127, the same scale. Heel of a shift mode = the input bit for bit, no latency (tested) |
| Whammy modes | 2 OCT UP .. 2 OCT DN, DIVE BOMB; wet only | the same ten. Dive Bomb = 3 octaves down (our reading of how far the pedal's goes). Wet only by default; MIX is ours |
| Harmony modes | the voice moves from the first interval (heel) to the second (toe); the input stays | the same nine. Where the names leave the quality open we took the choice a player expects over a major chord: 5th>b7 (bluesy), 5th>6th (major 6th), 3rd>4th (major 3rd). Voice at 0.78 x MIX, dry at 1 - 0.22 x MIX, so the sum sits at the dry level. Ours: Oct Up+Dn (the voice falls two octaves) |
| Detune | heel = dry only; toward the toe mixes in the detuned signal | ours in detail: two voices, one flat on the left and one sharp on the right, 8 cents (Lite) or 22 cents (Deep), faded in by the treadle |
| CLASSIC / CHORDS | Classic for single notes, Chords for full chords | CLASSIC = a pitch-synchronous two-grain shifter on a YIN tracker (from Sitarz): every grain jump is a whole number of the input's periods, so single notes shift exactly (0.05 cents worst). CHORDS = one read tap with splices placed by normalised cross-correlation (search +-11 ms, 22 ms window, 8 ms correlation length, crossfade 10 ms / max(1, ratio), Hermite read), polyphonic. Default CHORDS: on an MPC the input is as often a loop as a note |
| Bypass | true bypass | ENGAGE: the input untouched (tested bit-exact) |

Ours, not on the pedal: LEVEL (param 0, -30..+6 dB), MIX, TONE (a low-pass on the voice, 1.5 to 18 kHz), RISE / FALL
(a full sweep in 0..2000 ms, default 60 / 90), CURVE, QUANTIZE (glissando to semitones, major, minor, minor
pentatonic, 5ths and octaves), KICK, the Custom mode (HEEL / TOE -36..+24) and the whole MOTION page.

## Accuracy, measured (`tests/dsp_test.cpp`)

* At the toe of all ten shift modes, on single notes at 196, 330 and 440 Hz: CLASSIC 0.05 cents worst.
* CHORDS: 2.2 cents worst on those notes; **up to about 10 cents on the notes of a held A major chord** (10.4 cents
  worst). We tried windows of 22 to 40 ms, correlation lengths of 8 to 30 ms and searches of
  11 to 20 ms, and with pure sines: the bias doesn't move. The splices line up with the period the chord's notes
  share, and equal-tempered notes don't share one exactly, so each note carries a small steady offset. The test
  allows 12 cents on chord notes and 3 on single notes. This is the honest limit of a low-CPU splice shifter.
* 44.1 and 96 kHz: 2 octaves up within 3 cents on both engines; switching engines mid-note stays finite.

## MOTION

The motion clock is the MPC's song position (ppq) while it plays, and free-runs at its tempo while stopped, so a
pattern started on the downbeat stays on it. WAVE adds DEPTH x shape(cycle) to TREADLE; RANDOM picks a new spot each
cycle; BOUNCE is a falling ball. STEPS plays STEP 1..LENGTH, one step per RATE. LOOP has 128 points per loop: with REC
on, every point the playhead passes takes the treadle (skipped points too, so a fast tempo leaves no holes); with REC
off it plays them back with linear interpolation. The recording is part of the saved state. Then the glide (RISE /
FALL), CURVE and QUANTIZE apply to the moving treadle exactly as to a foot.

## BENT (REV GC-80)

The pedal's DSP board after a circuit bender got to it. Bend off = the stock pedal, bit for bit (tested with every
mode kind, both engines and motion on).

| Bend | Board | What it does |
|---|---|---|
| Sag | the treadle pot worn through | the treadle jitters up to 12 % round where it is and drops to the heel now and then |
| Spring | the damping cap pulled | a spring-mass on the treadle: 7 to 4 Hz, damping falling to 0.1, so it overshoots and rings |
| Splice | an SRAM address line lifted | short raw grains, period lock off (CLASSIC) and correlation off (CHORDS): the 1989 pedal's gnarl |
| Clock | a trimpot across the crystal | the voice held for up to 16 samples and quantised down to 4 bits |
| Flutter | a loose wiper | the voice's pitch wanders up to 60 cents |
| Spiral | a bodge from the output back to the input | soft-clipped feedback, so each shift is shifted again |
| Tracker | a jumper on the interval logic | the interval slips by an octave up or down, a fifth up or a fourth down |

## Levels (house rule)

Against bypass, on a plucked riff and a chord: defaults +0.0 dB, toe down -1.1 / -0.1 dB; every program -3.6 to
+0.4 dB, highest peak 0.54.

## CPU

PC, one core: CHORDS 2 octaves up 1.45 %, CLASSIC 0.64 %, dive bomb 0.55 %, detune 0.21 %, motion with the bends
0.67 %. The treadle, motion and bends run every 32 samples; the YIN tracker every few ms and only in CLASSIC. Not
measured on the MPC yet.

## Face

Drawn in `tools/make_skin.py`; the BENT board in `tools/bent_spec.py` with the family's `tools/bent_board.py`. Ours,
not the pedal's panel (no red box, no treadle trade dress):

- a grape metal-flake box with cream print;
- MODE (butter, a menu of all 23 modes), MIX and TONE (mint) down the left, with the ENGAGE LED and footswitch;
- a chrome treadle in perspective with a ribbed rubber pad and "swoopz" embossed, drawn as a 48-frame film strip
  that tilts as TREADLE moves, a reflection band sliding across it, and a 13-lamp mint pitch ladder beside it
  (HEEL to TOE); the KICK LED and footswitch under it;
- the outboard panel: SWOOP (Rise, Fall, Curve, Quantize), RANGE (Engine, Heel, Toe, Level) and a chart of the modes;
- MOTION page: MOVE, LOOP and the eight STEPS, with a short "how it moves" note;
- BENT page: the board, a slide whistle etched in the copper.

## Reskin 2026-12-14 (0.2.0): the pedal, in 3D

Asked for by the user on 2026-12-14 ("do what you did with Junkz and Howlz"): the same route (handbook
`references/pedal-3d-process.md`). The 0.1.0 face above (grape metal flake, chrome treadle) is replaced by a rendered
lacquer-red box with a black rocking treadle. Skin only: no DSP, parameter or Q-Link change (`skins/Q-Links.json` is
byte-identical to 0.1.0, checked with `cmp`).

No product photo was kept for this one (nothing in `briefs/`): the layout is modelled from the treadle-pedal family
the plugin is named after (a long treadle on the left, a narrow control column on the right, a vertical lamp ladder,
red enamel, hollow poster lettering on the treadle), seen in a browser only. All geometry, lettering and artwork are
ours. Files: `tools/face_geom.py` (positions, inches), `tools/face_paint.py` (the flat prints of the box and the
treadle), `tools/render_pedal.py` (Blender 5.1: the box with its pocket, the treadle on an axle, the hardware),
`tools/chassis/` (checked in: the plate, `anchors.json`, the KICK toggle patches, 33 treadle frames),
`tools/make_skin.py` (live parts + the control deck).

| Part | Swoopz 0.2.0 |
|---|---|
| Box | lacquer red (172, 24, 32), cream print, a double frame, rosettes round four black screws, side jacks |
| Treadle | black satin pad with grip ribs at both ends, a chrome bezel, hollow **SWOOPZ** in poster letters reading from the heel up (cream outline, red fill); it sits on an axle 62 % of the way down and rocks +-16 degrees. 33 frames rendered as patches of whole screen pixels, played by TREADLE or a vertical drag; the sheen on the pad moves with the tilt |
| Pitch ladder | 13 lamps (TOE at the top, HEEL at the bottom); a 13-frame film strip bound to TREADLE lights them from the heel up, the top one hottest |
| MODE, MIX, TONE | black knurled knobs, white pointers drawn along the knob's own perspective (127 frames each); ticks round them; the values show on the deck |
| KICK | a chrome mini toggle, rendered up (TOE) and down |
| ENGAGE | a lens in a chrome bezel (lit red while engaged) and a chrome footswitch |
| Our spin | the slide-whistle swoosh gliding from the heel of the treadle out to the footswitch; the Greasy.wtf mark in the top corner |

Screen: the pedal on the left of both PEDAL and MOTION, a black CONTROL DECK on the right in the same Q-Link columns as
before (PEDAL: Mode / Mix / Tone / Engage, Treadle / Kick, Rise / Fall / Curve / Quantize, Engine / Heel / Toe / Level;
MOTION: Motion / Rate / Shape / Depth, Rec / Length / Treadle / Kick, Steps 1-4, Steps 5-8) with a brushed-aluminium
card (the mode chart on PEDAL, "how it moves" on MOTION). BENT untouched.

Open: the red is softened from a primary (house rule for loud faces); change `RED` in `tools/face_paint.py` and
`tools/render_pedal.py` together to restyle (the old grape is gone from the skin). The treadle strip is the biggest file
(about 3.3 MB, 33 frames at 256 colours): fewer frames or a smaller patch shrink it. The ladder is a 13-frame Image film
strip bound to TREADLE (the same mechanism as the ENGAGE LED's two frames); not yet seen on an MPC.

## Desk and margins 2027-01-01 (0.2.1)

PEDAL and MOTION lie on the butcher-block desk (handbook `desk-and-margins.md`); BENT is unchanged. Pedal at 95 %
(camera 29.5 -> 31.05). The 33 treadle frames are baked transparent and `make_skin.py` lays each over the same desk
crop as the page. MIX / TONE touch cells are 62 px (MODE 76). Order: `face_paint.py`, `desk_wood.py --out
tools/chassis`, `render_pedal.py -- --desk`, `render_pedal.py`.
