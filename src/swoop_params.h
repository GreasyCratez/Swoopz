// swoop_params.h - Swoopz parameter list.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, the Q-Links and the MPC Sample Knob FX mapping
// depend on it). Only ever append.
//
// The treadle pitch pedal this is modelled on has one rocking TREADLE (its MIDI treadle is CC11: 0 = toe up / heel
// down, 127 = toe down), a mode knob, a CLASSIC / CHORDS switch and a bypass footswitch. TREADLE keeps that 0..127
// scale. Everything after ENGAGE is ours.

#pragma once

namespace swp {

enum P
{
    // --- param 0: LEVEL (ours; the host nudges parameter 0 on every load: an output level is harmless) ------------
    kLevel,
    // --- the pedal: treadle, mode knob, algorithm switch ---------------------------------------------------------
    kTreadle, kMode, kEngine,
    // --- ours: how the shifted voice sits and how the treadle moves ----------------------------------------------
    kMix,                                      // shift modes: dry .. wet; harmony / detune modes: the voice's level
    kRise, kFall,                              // treadle glide: heel -> toe and toe -> heel, ms for a full sweep
    kCurve, kQuant,                            // treadle response; glissando steps (semitones or a scale)
    kHeel, kToe,                               // CUSTOM mode's two intervals, semitones
    kTone,                                     // low-pass on the shifted voice
    kKick, kEngage,                            // KICK footswitch: the treadle to the toe while latched; bypass footswitch
    // --- MOTION: the treadle moved for you, in time with the MPC ---------------------------------------------------
    kMotion, kRate, kShape, kDepth,            // Off / Wave / Steps / Loop; sync division; wave shape; how far it rocks
    kRec, kLength,                             // Loop: record the treadle; Steps: how many steps
    kStep1, kStep2, kStep3, kStep4, kStep5, kStep6, kStep7, kStep8,
    // --- BENT page: bends on the DSP board, all inert while Bend is down ------------------------------------------
    kBSag, kBSpring, kBSplice, kBClock, kBFlutter, kBSpiral, kBTracker, kBend,
    kNumParams
};

}  // namespace swp
