// swoop_programs.h - Swoopz parameter defaults, names of the choices, factory programs, and how a full set of
// parameter values becomes engine settings. Shared by the plugin (src/Swoopz.cpp) and the tests, so the tests render
// the programs that ship.
//
// SPDX-License-Identifier: MIT

#pragma once

#include "swoop_engine.h"
#include "swoop_params.h"

#include <algorithm>
#include <cmath>
#include <string>
#include <vector>

namespace swp {

inline std::vector<std::string> modeNames()
{
    std::vector<std::string> v;
    for (int i = 0; i < swz::kNumModes; ++i) v.push_back(swz::modeDef(i).name);
    return v;
}
inline std::vector<std::string> rateNames()
{
    return { "1/32", "1/16T", "1/16", "1/8T", "1/8", "1/4T", "1/8D", "1/4", "1/4D", "1/2", "1 Bar", "2 Bars", "4 Bars", "8 Bars" };
}
inline std::vector<std::string> shapeNames() { return { "Sine", "Triangle", "Ramp Up", "Ramp Down", "Square", "Random", "Bounce" }; }
inline std::vector<std::string> curveNames() { return { "Linear", "Slow", "Fast", "S-Curve" }; }
inline std::vector<std::string> quantNames() { return { "Smooth", "Semis", "Major", "Minor", "Penta", "5ths+8ves" }; }
inline std::vector<std::string> motionNames() { return { "Off", "Wave", "Steps", "Loop" }; }
inline std::vector<std::string> engineNames() { return { "Classic", "Chords" }; }

// Every parameter's default, on its plain scale (choices and ints as their index; toggles 0 / 1).
inline float defaultValue(int i)
{
    static const float steps[8] = { 0, 32, 64, 96, 127, 96, 64, 32 };
    if (i >= kStep1 && i <= kStep8) return steps[i - kStep1];
    switch (i)
    {
        case kLevel: return 0.0f;        // dB
        case kTreadle: return 0.0f;      // heel down
        case kMode: return 1.0f;         // Oct Up
        case kEngine: return 1.0f;       // Chords: anything the MPC throws at it
        case kMix: return 100.0f;
        case kRise: return 60.0f;
        case kFall: return 90.0f;
        case kHeel: return 0.0f;
        case kToe: return 12.0f;
        case kTone: return 80.0f;        // about 12 kHz, the pedal's own wet bandwidth
        case kEngage: return 1.0f;
        case kRate: return 7.0f;         // 1/4
        case kDepth: return 100.0f;
        case kLength: return 8.0f;
        default: return 0.0f;
    }
}

struct KV { int p; float v; };
struct ProgDef { const char* name; std::vector<KV> kv; };

// Mode index: 0 2 Oct Up, 1 Oct Up, 2 5th Up, 3 4th Up, 4 2nd Down, 5 4th Down, 6 5th Down, 7 Oct Down, 8 2 Oct Down,
// 9 Dive Bomb, 10 Oct Dn>Up, 11 5th>4th Dn, 12 4th>3rd Dn, 13 5th>b7 Up, 14 5th>6th Up, 15 4th>5th Up, 16 3rd>4th Up,
// 17 b3>3rd Up, 18 2nd>3rd Up, 19 Detune Lite, 20 Detune Deep, 21 Oct Up+Dn, 22 Custom.
// Rate: 0 1/32 .. 7 1/4, 9 1/2, 10 1 Bar, 11 2 Bars, 12 4 Bars. Program 0 is a working, engaged pedal (Knob FX).
inline const std::vector<ProgDef>& programs()
{
    static const std::vector<ProgDef> list = {
        { "Init", {} },
        { "Rage Squeal", { { kMode, 0 }, { kEngine, 0 }, { kRise, 25 }, { kFall, 140 }, { kTone, 90 } } },
        { "Sub Drop Bass", { { kMode, 7 }, { kTreadle, 127 }, { kTone, 58 } } },
        { "Garage Octave Riff", { { kMode, 7 }, { kTreadle, 127 }, { kEngine, 0 }, { kMix, 55 }, { kTone, 70 } } },
        { "Slow Crawl", { { kMode, 1 }, { kRise, 1800 }, { kFall, 1800 }, { kCurve, 3 } } },
        { "Tape Stop Loop", { { kMode, 22 }, { kHeel, 0 }, { kToe, -24 }, { kMotion, 1 }, { kShape, 2 }, { kRate, 10 },
                                 { kCurve, 1 }, { kRise, 0 }, { kFall, 30 }, { kTone, 70 } } },
        { "4 Bar Riser", { { kMode, 22 }, { kHeel, 0 }, { kToe, 12 }, { kMotion, 1 }, { kShape, 2 }, { kRate, 12 }, { kCurve, 1 },
                              { kRise, 0 }, { kFall, 0 }, { kMix, 70 } } },
        { "Trap Wobble 808", { { kMode, 7 }, { kMotion, 1 }, { kShape, 0 }, { kRate, 4 }, { kDepth, 60 }, { kRise, 0 },
                                  { kFall, 0 }, { kTone, 62 } } },
        { "Fifth Harmony Lead", { { kMode, 13 }, { kEngine, 0 }, { kMix, 85 } } },
        { "Sweet Thirds", { { kMode, 16 }, { kMix, 75 }, { kTone, 72 } } },
        { "Octave Stack", { { kMode, 10 }, { kTreadle, 127 }, { kMix, 80 }, { kTone, 66 } } },
        { "Lush Doubler", { { kMode, 19 }, { kTreadle, 127 } } },
        { "Wide Chorus Vox", { { kMode, 20 }, { kTreadle, 110 } } },
        { "Step Melody", { { kMode, 22 }, { kHeel, 0 }, { kToe, 12 }, { kQuant, 2 }, { kMotion, 2 }, { kRate, 4 }, { kRise, 20 },
                              { kFall, 20 }, { kStep1, 0 }, { kStep2, 43 }, { kStep3, 74 }, { kStep4, 127 }, { kStep5, 74 },
                              { kStep6, 43 }, { kStep7, 95 }, { kStep8, 21 } } },
        { "Octave Hopper", { { kMode, 22 }, { kHeel, -12 }, { kToe, 12 }, { kQuant, 5 }, { kMotion, 2 }, { kRate, 2 }, { kRise, 0 },
                                { kFall, 0 }, { kMix, 70 }, { kStep1, 0 }, { kStep2, 127 }, { kStep3, 64 }, { kStep4, 127 },
                                { kStep5, 0 }, { kStep6, 64 }, { kStep7, 127 }, { kStep8, 64 } } },
        { "Seasick Vibrato", { { kMode, 22 }, { kHeel, -1 }, { kToe, 1 }, { kMotion, 1 }, { kShape, 0 }, { kRate, 3 }, { kRise, 0 },
                                  { kFall, 0 } } },
        { "Random Penta Robot", { { kMode, 22 }, { kHeel, -12 }, { kToe, 12 }, { kQuant, 4 }, { kMotion, 1 }, { kShape, 5 },
                                     { kRate, 2 }, { kRise, 0 }, { kFall, 0 } } },
        { "Bouncing Ball", { { kMode, 1 }, { kMotion, 1 }, { kShape, 6 }, { kRate, 9 }, { kCurve, 2 }, { kRise, 0 }, { kFall, 0 } } },
        { "Chipmunk Vox", { { kMode, 1 }, { kTreadle, 127 }, { kTone, 95 } } },
        { "Villain Voice", { { kMode, 6 }, { kTreadle, 127 }, { kTone, 55 } } },
        { "Gliss Stairs", { { kMode, 0 }, { kQuant, 1 }, { kMotion, 1 }, { kShape, 1 }, { kRate, 11 }, { kRise, 0 }, { kFall, 0 },
                               { kMix, 60 } } },
        { "Dive Bomb", { { kMode, 9 }, { kEngine, 0 }, { kRise, 700 }, { kFall, 120 }, { kCurve, 2 } } },
        { "Foot Loop 1 Bar", { { kMotion, 3 }, { kRate, 10 } } },
        // the BENT page
        { "Bent: Worn Treadle", { { kMode, 1 }, { kMotion, 1 }, { kRate, 9 }, { kBend, 1 }, { kBSag, 90 } } },
        { "Bent: Springy Foot", { { kMode, 0 }, { kMotion, 2 }, { kRate, 7 }, { kLength, 2 }, { kStep1, 0 }, { kStep2, 127 },
                                     { kRise, 0 }, { kFall, 0 }, { kMix, 70 }, { kBend, 1 }, { kBSpring, 100 } } },
        { "Bent: Gnarly 89", { { kMode, 1 }, { kTreadle, 127 }, { kEngine, 0 }, { kBend, 1 }, { kBSplice, 90 }, { kBClock, 50 } } },
        { "Bent: Spiral Stairs", { { kMode, 2 }, { kTreadle, 127 }, { kMix, 60 }, { kBend, 1 }, { kBSpiral, 85 } } },
        { "Bent: Drunk Tracker", { { kMode, 7 }, { kTreadle, 127 }, { kBend, 1 }, { kBTracker, 70 }, { kBFlutter, 60 } } },
    };
    return list;
}

// A program's full set of plain values.
inline std::vector<float> programValues(const ProgDef& p)
{
    std::vector<float> v((size_t)kNumParams);
    for (int i = 0; i < kNumParams; ++i) v[(size_t)i] = defaultValue(i);
    for (const KV& x : p.kv) v[(size_t)x.p] = x.v;
    return v;
}

// Plain parameter values -> engine settings (what the plugin does every block).
inline swz::Settings toSettings(const float* v)
{
    auto I = [&](int i) { return (int)std::lround(v[i]); };
    auto B = [&](int i) { return v[i] >= 0.5f; };
    swz::Settings s;
    s.engage = B(kEngage);
    s.level = v[kLevel];
    s.treadle = std::clamp(v[kTreadle], 0.0f, 127.0f);
    s.mode = std::clamp(I(kMode), 0, swz::kNumModes - 1);
    s.engine = std::clamp(I(kEngine), 0, 1);
    s.mix = v[kMix];
    s.rise = std::max(0.0f, v[kRise]); s.fall = std::max(0.0f, v[kFall]);
    s.curve = std::clamp(I(kCurve), 0, swz::kNumCurves - 1);
    s.quant = std::clamp(I(kQuant), 0, swz::kNumQuants - 1);
    s.heel = std::clamp(I(kHeel), -36, 24); s.toe = std::clamp(I(kToe), -36, 24);
    s.tone = v[kTone];
    s.kick = B(kKick);
    s.motion = std::clamp(I(kMotion), 0, swz::kNumMotions - 1);
    s.rate = std::clamp(I(kRate), 0, swz::kNumRates - 1);
    s.shape = std::clamp(I(kShape), 0, swz::kNumShapes - 1);
    s.depth = v[kDepth];
    s.rec = B(kRec);
    s.length = std::clamp(I(kLength), 1, 8);
    for (int k = 0; k < 8; ++k) s.steps[k] = std::clamp(v[kStep1 + k], 0.0f, 127.0f);
    s.bend = B(kBend);
    s.bSag = v[kBSag]; s.bSpring = v[kBSpring]; s.bSplice = v[kBSplice]; s.bClock = v[kBClock];
    s.bFlutter = v[kBFlutter]; s.bSpiral = v[kBSpiral]; s.bTracker = v[kBTracker];
    return s;
}

}  // namespace swp
