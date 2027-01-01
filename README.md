# Swoopz

![Swoopz](docs/screenshots/swoopz.png)

Swoopz is a treadle pitch pedal for standalone Akai MPCs, in the style of the classic expression-pedal pitch shifter
that guitarists rock for squeals, dive bombs and octave riffs. Rock the TREADLE from heel to toe and your audio swoops
up or down by the MODE's interval: up to two octaves up, down to three octaves down, or a harmony voice that glides
between two intervals over the dry signal. Two engines: CLASSIC tracks one note at a time and lands exactly in tune;
CHORDS takes anything the MPC throws at it (chords, loops, drums, vocals).

The pedal only moves when a foot moves it. Swoopz adds the foot: RISE and FALL set how fast the treadle travels, KICK
throws it to the toe while latched, and the MOTION page rocks it for you in time with the MPC: a synced WAVE, an
8-step STEPS sequence, or a LOOP that records your own treadle moves for a bar and plays them back.

![Swoopz, PEDAL page](docs/skin-preview/Swoopz%20-%20PEDAL%20(clean).png)

Hear it: [docs/demo/swoopz-demo.mp3](docs/demo/swoopz-demo.mp3) (a guitar riff, a power chord and a beat, dry, then
through Init, Rage Squeal, Dive Bomb, Fifth Harmony Lead, Lush Doubler, Sub Drop Bass, 4 Bar Riser, Step Melody,
Trap Wobble 808, Tape Stop Loop, Bent: Gnarly 89 and Bent: Spiral Stairs; rendered by `tests/render_demo.cpp` at
44.1 kHz and 96 BPM).

Not affiliated with or endorsed by the makers of the original hardware.

**Status:** 0.2.1 (2027-01-01): skin only, the butcher-block desk behind PEDAL and MOTION; tested on
the MPC Key 61. 0.2.0 (2026-12-14): built and tested offline (DSP tests pass, validator 0 errors, host_sim PASS) and tried
on an MPC Key 61 (firmware 3.10.1.12). First public release; the new 3D pedal skin is the only change from the 0.1.0
test build (no DSP, parameter or Q-Link change).

## Requirements

* An MPC with MPC OS 3.10.1 or later.
* On the MPC, set **Preferences > Enhancements (Beta) > Enable Enhancements** and **External Plugin Support**.

## Install

1. Copy the folder `GreasyCratez - VST - Swoopz` into the folder `VST2 Plugins` at the root of an MPC drive.
2. Restart the MPC.
3. Add Swoopz as an insert effect: **External VST Plugins > GreasyCratez > Swoopz**.

To remove Swoopz, delete the folder.

## MPC Sample (Knob FX)

Swoopz also runs on the MPC Sample as a Knob FX. You need firmware 1.4.0 or later. Set **MIDI Config > Dev
Enhancements (Beta) > Custom Plug-In Support**. Install Swoopz through the microSD card in SD Card Access mode. The
MPC Sample shows no plugin pages. The other controls keep the values of the loaded program.

| Knob | Without Shift | With Shift |
|---|---|---|
| 1 | Treadle | Rise |
| 2 | Mode | Fall |
| 3 | Mix | Tone |

## Playing it on an MPC

The MPC has no expression jack, so the treadle is a parameter. Any of these is a foot:

* **A Q-Link.** Touch the treadle: its Q-Link bank holds TREADLE and KICK. Turn it like a pedal.
* **Automation.** Record the Q-Link moves into a sequence, or draw them.
* **KICK.** One touch throws the treadle to the toe at the RISE speed, another brings it back at the FALL speed.
  Good on a pad's Q-Link or as a momentary in automation.
* **MOTION.** The treadle moves by itself, locked to the MPC's tempo and song position (it free-runs at the MPC's
  tempo while stopped).

## The controls

PEDAL page:

| Control | What it does |
|---|---|
| TREADLE | 0 = heel (toe up), 127 = toe down, the same scale as the pedal family's MIDI treadle (CC 11). |
| MODE | 23 modes, below. |
| MIX (ours) | Shift modes: dry to wet (default all wet, like the pedal). Harmony and detune modes: how loud the voice is over the dry signal. |
| TONE (ours) | A low-pass on the shifted voice, 1.5 kHz to 18 kHz (default about 11 kHz). Darker hides the shifter's grain on big shifts. |
| ENGAGE | On / off. Bypass is clean: the input passes untouched. |
| KICK (ours) | Latching: the treadle goes to the toe while on. |
| RISE / FALL (ours) | How long a full heel-to-toe (RISE) or toe-to-heel (FALL) sweep takes, 0 to 2000 ms (default 60 / 90 ms). 0 = instant. A slow FALL makes every move land like a whammy bar letting go. |
| CURVE (ours) | The treadle's response: Linear, Slow (more travel near the heel), Fast (most of the shift early), S-Curve. |
| QUANTIZE (ours) | Smooth, or a glissando: the sweep steps through Semis, a Major or Minor scale, Penta (minor pentatonic) or 5ths+8ves. |
| ENGINE | CLASSIC: one note at a time, exactly in tune (measured 0.05 cents), best on a bass line, a lead or a vocal. CHORDS (default): polyphonic, anything goes, within about 2 cents on single notes. |
| HEEL / TOE | The Custom mode's two intervals, -36 to +24 semitones each. |
| LEVEL (ours) | Output level, -30 to +6 dB. |

The modes:

| Kind | Modes | Heel | Toe |
|---|---|---|---|
| Shift (wet only) | 2 Oct Up, Oct Up, 5th Up, 4th Up, 2nd Down, 4th Down, 5th Down, Oct Down, 2 Oct Down, Dive Bomb (3 octaves down) | no shift | the interval |
| Harmony (dry kept) | Oct Dn>Up, 5th>4th Dn, 4th>3rd Dn, 5th>b7 Up, 5th>6th Up, 4th>5th Up, 3rd>4th Up, b3>3rd Up, 2nd>3rd Up, and ours: Oct Up+Dn | the first interval | the second |
| Detune (dry kept) | Detune Lite (8 cents), Detune Deep (22 cents) | dry only | a flat voice left, a sharp voice right |
| Custom (ours) | your HEEL and TOE, -36 to +24 semitones | HEEL | TOE |

MOTION page:

| Control | What it does |
|---|---|
| MOTION | Off, Wave, Steps or Loop. The motion is added to TREADLE, so TREADLE sets where it starts from. |
| RATE | The cycle (Wave), the step (Steps) or the loop length (Loop), synced: 1/32 to 8 bars, triplets and dotted included. |
| SHAPE | Wave: Sine, Triangle, Ramp Up, Ramp Down, Square, Random (a new spot every cycle) or Bounce. |
| DEPTH | How far the motion rocks the treadle, 0 to 100 %. |
| STEP 1 to 8, LENGTH | Steps: each step's treadle position and how many steps play. With QUANTIZE on, a step sequence is a melody. |
| REC | Loop: while REC is on, the treadle you move is recorded into the loop (128 points a loop); turn it off and the loop plays back. The recording is saved with the project. |

28 programs: Init (Oct Up, Chords, heel down: a working pedal on load), Rage Squeal, Sub Drop Bass, Garage Octave Riff,
Slow Crawl, Tape Stop Loop, 4 Bar Riser, Trap Wobble 808, Fifth Harmony Lead, Sweet Thirds, Octave Stack, Lush
Doubler, Wide Chorus Vox, Step Melody, Octave Hopper, Seasick Vibrato, Random Penta Robot, Bouncing Ball, Chipmunk Vox,
Villain Voice, Gliss Stairs, Dive Bomb, Foot Loop 1 Bar, and five Bent programs (Worn Treadle, Springy Foot, Gnarly 89,
Spiral Stairs, Drunk Tracker). Every program is level-matched to the dry signal (-3.6 to +0.4 dB).

## Pages and Q-Links

Touch a control to put its Q-Link bank on the four Q-Link knobs. Each bank is one column of the screen, top to bottom.

| Page | Banks |
|---|---|
| PEDAL | Mode, Mix, Tone, Engage · Treadle, Kick · Rise, Fall, Curve, Quantize · Engine, Heel, Toe, Level |
| MOTION | Motion, Rate, Shape, Depth · Rec, Length, Treadle, Kick · Steps 1 to 4 · Steps 5 to 8 |
| BENT | Sag, Spring, Splice, Clock · Flutter, Spiral, Tracker, Bend |

In Program mode the Q-Links hold Treadle, Mode, Mix, Kick · Rise, Fall, Curve, Quantize · Engine, Tone, Heel, Toe ·
Motion, Rate, Depth, Level.

## What works, what does not

* Works (tested on the computer, `tests/dsp_test.cpp`): at the toe, CLASSIC lands within 0.05 cents on single notes
  and CHORDS within 2.2 cents; the heel of a shift mode passes the input unshifted; harmony modes glide from one
  interval to the other; RISE and FALL take the time they say; QUANTIZE lands on its notes; WAVE, STEPS and LOOP lock
  to the transport; bypass bit-exact; BENT off bit-identical; random settings for 30 s with no NaN or overs; in tune at
  44.1, 48 and 96 kHz. host_sim PASS (the settings come back on reload).
* CHORDS on a chord: each note of a held chord sits up to about 10 cents off at the toe (2.2 cents on a single note).
  A splice shifter lines its splices up with the chord's shared period, and equal-tempered notes don't share one
  exactly. You hear it as a slight beating on big held chords, as on any polyphonic shifter; switch to CLASSIC for a
  single-note line.
* Expression pedal support is not implemented: there is no way yet to drive the treadle from a real expression pedal
  or MIDI controller; use the TREADLE parameter or one of the other feet.
* Not like the pedal: no expression jack or MIDI inside the MPC, so the treadle is a parameter (see "Playing it");
  the pedal's MIDI-only settings are knobs here; MIX, TONE, LEVEL, KICK, RISE / FALL, CURVE, QUANTIZE, MOTION, the
  Custom mode and Oct Up+Dn are ours.
* Big shifts down (2 octaves and the dive bomb) grain and flutter on bright material, as they do on the hardware. The
  dive bomb is meant to.

## CPU

On one PC core: CHORDS 2 octaves up 1.5 %, CLASSIC 0.6 %, detune 0.2 %, with MOTION and the bends on 0.7 %.
host_sim measures 0.04 % of a block on average. Not measured on the MPC yet; a pitch shifter is light, so it should sit
comfortably among other inserts.

## BENT

The pedal's DSP board after a circuit bender got to it (REV GC-80). Bend down = the stock pedal, bit for bit.

| Bend | What it does |
|---|---|
| Sag | The treadle pot worn through: the pitch scratches around where you leave it and drops out to the heel now and then. |
| Spring | The treadle's damping pulled: it overshoots and wobbles round where you put it, like a foot on a spring. |
| Splice | A memory address line lifted: short raw grains with no smoothing, the gnarly sound of the 1989 original. |
| Clock | The clock starved: the voice drops in sample rate and bit depth, grainy and aliased. |
| Flutter | A loose wiper: the voice's pitch wanders up to 60 cents. |
| Spiral | The output bodged back into the input: each shift is shifted again, a staircase that climbs or falls. |
| Tracker | A jumper on the interval logic: the shift slips an octave or a fifth now and then. |

## Look

0.2.0: the pedal as a 3D object, after the treadle-pitch pedals it is modelled on: a lacquer-red box with a long black
treadle that rocks in its pocket as you move TREADLE (33 rendered positions), a 13-lamp pitch ladder lighting from HEEL
to TOE, the MODE, MIX and TONE knobs, a chrome KICK toggle, the ENGAGE lamp and a chrome footswitch, with the
Greasy.wtf mark in the top corner and a slide-whistle swoosh gliding out to the footswitch. A black control deck beside
it holds the Q-Link columns, their values and a card with the chart of the modes; the MOTION page keeps the same
pedal on the left, so the treadle rocks while the motion plays. The BENT page is unchanged (a slide whistle etched in
the copper). Details in `docs/DESIGN.md`.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez) and [mpcplug.com](https://mpcplug.com).
The plugins are free. [Leave a tip](https://ko-fi.com/greazy).

## Licence

MIT, Copyright (c) 2026 GreasyCratez. Fonts: OFL (`tools/fonts/`). All DSP is original; the original pedals' manuals
were used as a reference only.

## Changes

* **0.2.1** (2027-01-01): PEDAL and MOTION now lie on a butcher-block desk (skin only).
* **0.2.0** (2026-12-14): new 3D pedal skin (skin only; the DSP, parameters, Q-Links and presets are untouched).
* **0.1.0** (2026-12-14): first build (internal test build, never released).
