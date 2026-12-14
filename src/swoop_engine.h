// swoop_engine.h - Swoopz DSP: a treadle pitch pedal for standalone MPCs.
//
// SPDX-License-Identifier: MIT
//
// Signal flow (stereo in, stereo out; the shifted voice is made from the mono sum, as the pedal's own mono path is):
//
//   treadle target  = TREADLE, or KICK (toe), or MOTION (Wave / Steps / Loop, locked to the MPC's tempo and position)
//                   -> [Sag bend] -> RISE / FALL glide (a foot moving at a set speed) -> [Spring bend] -> CURVE
//                   -> interval = heel + curve x (toe - heel) of the MODE -> [Tracker bend] -> QUANTIZE (glissando)
//                   -> 2 ms de-zip -> pitch ratio (+ [Flutter bend])
//   x = (L + R) / 2 [+ Spiral bend feedback] -> CLASSIC (pitch-synchronous, one note at a time, tracks the period)
//                                             or CHORDS  (polyphonic splice shifter, correlation-aligned splices)
//                                             DETUNE modes: two splice voices, one a few cents flat, one sharp
//               -> TONE low-pass -> [Clock bend] -> mixed with the dry input -> LEVEL -> ENGAGE (true bypass)
//
// Our reading of the pedal family (sources in docs/DESIGN.md):
//   * SHIFT modes (2 octaves up .. dive bomb): wet only. Heel = no shift (the input itself, no latency), toe = the
//     interval. MIX is ours (dry .. wet), default all wet.
//   * HARMONY modes: the dry signal stays; the voice glides from the heel interval to the toe interval.
//   * DETUNE modes: heel = dry only; rocking forward fades in the detuned voices (ours: one flat on the left and one
//     sharp on the right, shallow 8 cents, deep 22 cents; the pedal's own detune is one voice, a few to 30 cents flat).
//   * CLASSIC vs CHORDS: the newer pedals offer the old single-note algorithm and a polyphonic one. Ours: CLASSIC is a
//     pitch-synchronous two-grain shifter (every grain jump a whole number of the input's periods, so single notes
//     shift exactly, measured 0.0 cents); CHORDS splices one read tap and picks each splice point by cross-correlation
//     (any material, chords, loops, drums, within about a cent on steady tones).
//
// Real-time rules: no allocation, no locks, no host calls; every buffer is a member, sized for 96 kHz.

#pragma once

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstring>

namespace swz {

constexpr float kPi = 3.14159265358979f;
constexpr int kCtl = 32;            // control rate: the treadle, motion and bends every 32 samples
constexpr int kLoopSlots = 128;     // the Loop recorder's slots across one loop

struct Rng
{
    uint32_t s = 1u;
    void seed(uint32_t v) { s = v ? v : 1u; }
    uint32_t next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
    float uni() { return (float)(next() >> 8) * (1.0f / 16777216.0f); }
    float bi() { return 2.0f * uni() - 1.0f; }
};

inline float mtof(float n) { return 440.0f * std::pow(2.0f, (n - 69.0f) / 12.0f); }
inline float dbGain(float db) { return db <= -59.9f ? 0.0f : std::pow(10.0f, db / 20.0f); }
inline float n127(float v) { return std::clamp(v / 127.0f, 0.0f, 1.0f); }

// ---- modes -------------------------------------------------------------------------------------------------------
enum Kind { kShiftKind, kHarmonyKind, kDetuneKind };
struct ModeDef { const char* name; int kind; float heel; float toe; };
constexpr int kNumModes = 23;
constexpr int kCustomMode = 22;

inline const ModeDef& modeDef(int i)
{
    // Intervals in semitones. The harmony pairs follow the 2012 pedal's list; where its names leave the quality open
    // ("7TH", "6TH", "3RD") we take the diatonic choice a player would expect over a major chord (b7 for the bluesy
    // 5th/7th, major 6th, major 3rd), and say so on the mode's own name.
    static const ModeDef m[kNumModes] = {
        { "2 Oct Up", kShiftKind, 0.0f, 24.0f },
        { "Oct Up", kShiftKind, 0.0f, 12.0f },
        { "5th Up", kShiftKind, 0.0f, 7.0f },
        { "4th Up", kShiftKind, 0.0f, 5.0f },
        { "2nd Down", kShiftKind, 0.0f, -2.0f },
        { "4th Down", kShiftKind, 0.0f, -5.0f },
        { "5th Down", kShiftKind, 0.0f, -7.0f },
        { "Oct Down", kShiftKind, 0.0f, -12.0f },
        { "2 Oct Down", kShiftKind, 0.0f, -24.0f },
        { "Dive Bomb", kShiftKind, 0.0f, -36.0f },
        { "Oct Dn>Up", kHarmonyKind, -12.0f, 12.0f },
        { "5th>4th Dn", kHarmonyKind, -7.0f, -5.0f },
        { "4th>3rd Dn", kHarmonyKind, -5.0f, -4.0f },
        { "5th>b7 Up", kHarmonyKind, 7.0f, 10.0f },
        { "5th>6th Up", kHarmonyKind, 7.0f, 9.0f },
        { "4th>5th Up", kHarmonyKind, 5.0f, 7.0f },
        { "3rd>4th Up", kHarmonyKind, 4.0f, 5.0f },
        { "b3>3rd Up", kHarmonyKind, 3.0f, 4.0f },
        { "2nd>3rd Up", kHarmonyKind, 2.0f, 4.0f },
        { "Detune Lite", kDetuneKind, 0.0f, 8.0f },     // heel/toe unused; toe = cents
        { "Detune Deep", kDetuneKind, 0.0f, 22.0f },
        { "Oct Up+Dn", kHarmonyKind, 12.0f, -12.0f },   // ours: the voice falls two octaves as you rock forward
        { "Custom", kShiftKind, 0.0f, 0.0f },            // heel / toe from HEEL and TOE
    };
    return m[std::clamp(i, 0, kNumModes - 1)];
}

// ---- motion ------------------------------------------------------------------------------------------------------
enum Motion { kMotionOff, kMotionWave, kMotionSteps, kMotionLoop, kNumMotions };
constexpr int kNumRates = 14;
inline float rateQuarters(int i)
{
    static const float q[kNumRates] = { 0.125f, 1.0f / 6.0f, 0.25f, 1.0f / 3.0f, 0.5f, 2.0f / 3.0f, 0.75f,
                                         1.0f, 1.5f, 2.0f, 4.0f, 8.0f, 16.0f, 32.0f };
    return q[std::clamp(i, 0, kNumRates - 1)];
}
enum Shape { kSine, kTriangle, kRampUp, kRampDown, kSquare, kRandom, kBounce, kNumShapes };
enum Curve { kLinear, kSlow, kFast, kSCurve, kNumCurves };
enum Quant { kSmooth, kSemis, kMajor, kMinor, kPenta, kFifths, kNumQuants };

struct Settings
{
    bool engage = true;
    float level = 0.0f;          // dB
    float treadle = 0.0f;        // 0..127 heel..toe
    int mode = 1;
    int engine = 1;              // 0 Classic, 1 Chords
    float mix = 100.0f;          // %
    float rise = 60.0f, fall = 90.0f;   // ms for a full sweep
    int curve = kLinear, quant = kSmooth;
    int heel = 0, toe = 12;      // Custom
    float tone = 80.0f;          // %
    bool kick = false;
    int motion = kMotionOff, rate = 7, shape = kSine;
    float depth = 100.0f;        // %
    bool rec = false;
    int length = 8;
    float steps[8] = { 0, 0, 0, 0, 0, 0, 0, 0 };
    bool bend = false;
    float bSag = 0, bSpring = 0, bSplice = 0, bClock = 0, bFlutter = 0, bSpiral = 0, bTracker = 0;   // 0..127
};

struct Transport
{
    bool playing = false, ppqValid = false, tempoValid = false;
    double ppq = 0.0, bpm = 120.0;
};

// Treadle response (CURVE) and its shapes, shared with the tests and the value display.
inline float curveOf(int c, float p)
{
    p = std::clamp(p, 0.0f, 1.0f);
    switch (c)
    {
        case kSlow: return p * p;
        case kFast: return 1.0f - (1.0f - p) * (1.0f - p);
        case kSCurve: return p * p * (3.0f - 2.0f * p);
        default: return p;
    }
}

// The scale degrees QUANTIZE snaps to (semitones above the input, repeated every octave; up and down).
inline float quantize(int q, float s, float prev)
{
    if (q == kSmooth) return s;
    static const float major[] = { 0, 2, 4, 5, 7, 9, 11 };
    static const float minor[] = { 0, 2, 3, 5, 7, 8, 10 };
    static const float penta[] = { 0, 3, 5, 7, 10 };
    static const float fifths[] = { 0, 7 };
    const float* deg = nullptr;
    int nd = 0;
    switch (q)
    {
        case kMajor: deg = major; nd = 7; break;
        case kMinor: deg = minor; nd = 7; break;
        case kPenta: deg = penta; nd = 5; break;
        case kFifths: deg = fifths; nd = 2; break;
        default: break;
    }
    float best = std::round(s);
    if (deg)
    {
        const float oct = std::floor(s / 12.0f);
        float bd = 1e9f;
        for (int o = -1; o <= 1; ++o)
            for (int k = 0; k < nd; ++k)
            {
                const float c = (oct + (float)o) * 12.0f + deg[k];
                const float d = std::fabs(c - s);
                if (d < bd) { bd = d; best = c; }
            }
    }
    // hysteresis: stay on the last step until the next one is clearly closer (no chatter at a Q-Link boundary)
    if (best != prev && std::fabs(s - prev) < std::fabs(s - best) + 0.25f) return prev;
    return best;
}

inline float waveOf(int shape, float ph, float held)
{
    ph -= std::floor(ph);
    switch (shape)
    {
        case kTriangle: return ph < 0.5f ? 2.0f * ph : 2.0f - 2.0f * ph;
        case kRampUp: return ph;
        case kRampDown: return 1.0f - ph;
        case kSquare: return ph < 0.5f ? 1.0f : 0.0f;
        case kRandom: return held;
        case kBounce: return std::fabs(std::sin(kPi * ph));
        default: return 0.5f - 0.5f * std::cos(2.0f * kPi * ph);   // sine, from the heel
    }
}

// ================================================================================================================
// CLASSIC: a two-grain delay-line shifter whose grain jumps are whole periods of the input (from Sitarz's bend).
// A plain two-tap shifter jumps its read point by a fixed window, so a steady note comes out mistuned by up to half the
// grain rate. Here every jump is a whole number of the input's periods (YIN on a 12 kHz copy every 10 ms, refined at
// the full rate), so a played note keeps its phase across the jump. Aperiodic input falls back to the plain window.
// ================================================================================================================
class Classic
{
public:
    static constexpr int kLen = 16384;
    static constexpr int kDecLen = 1024;

    void prepare(float fs)
    {
        fs_ = fs;
        shW_ = std::min(0.040f * fs_, (float)(kLen / 2));
        dec_ = std::max(1, (int)std::lround(fs_ / 12000.0f));
        reset();
    }
    void reset()
    {
        std::memset(sh_, 0, sizeof(sh_));
        std::memset(decBuf_, 0, sizeof(decBuf_));
        wr_ = 0; decW_ = 0; decN_ = 0; decAcc_ = 0.0f; decSince_ = 0; period_ = 0.0f; misses_ = 0;
        resetGrains();
    }
    void write(float x) { sh_[wr_ & (kLen - 1)] = x; }
    void advance() { ++wr_; }
    // the tracker runs only while the shifter is in (CPU)
    void track(float x)
    {
        decAcc_ += x;
        if (++decN_ < dec_) return;
        decBuf_[decW_ & (kDecLen - 1)] = decAcc_ / (float)dec_;
        ++decW_; decN_ = 0; decAcc_ = 0.0f;
        if (++decSince_ < 120) return;
        decSince_ = 0;
        constexpr int W = 192, maxLag = 230, minLag = 11;   // 52 .. 1090 Hz
        const int base = decW_ - (W + maxLag);
        auto at = [&](int i) { return decBuf_[(base + i) & (kDecLen - 1)]; };
        float energy = 0.0f;
        for (int j = 0; j < W; ++j) energy += at(j) * at(j);
        float found = 0.0f;
        if (energy > 1e-6f * (float)W)
        {
            float d[maxLag + 2];
            float run = 0.0f;
            d[0] = 1.0f;
            int best = -1;
            for (int t = 1; t <= maxLag + 1; ++t)
            {
                float acc = 0.0f;
                for (int j = 0; j < W; ++j) { const float df = at(j) - at(j + t); acc += df * df; }
                run += acc;
                d[t] = run > 0.0f ? acc * (float)t / run : 1.0f;
            }
            for (int t = minLag; t <= maxLag; ++t)
                if (d[t] < 0.2f)
                {
                    while (t + 1 <= maxLag && d[t + 1] < d[t]) ++t;
                    best = t;
                    break;
                }
            if (best > 0) found = refinePeriod((float)best * (float)dec_);
        }
        if (found > 0.0f) { period_ = found; misses_ = 0; }
        else if (++misses_ > 3) period_ = 0.0f;
    }
    void idleTracker() { decN_ = 0; decAcc_ = 0.0f; }

    // r = pitch ratio; glitch 0..1 (the Splice bend: short raw grains, period lock off, the 1989 pedal's gnarl)
    float shift(float r, float glitch, Rng& rng)
    {
        const float rate = r - 1.0f;
        const float maxD = (float)kLen - 8.0f;
        const float W = glitch > 0.0f ? shW_ * (1.0f - 0.85f * glitch) : shW_;
        float out = 0.0f, wsum = 0.0f;
        for (int g = 0; g < 2; ++g)
        {
            const int o = 1 - g;
            const float lo = std::min(ga_[g], gb_[g]), hi = std::max(ga_[g], gb_[g]);
            gd_[g] -= rate;
            const float other = o > g ? gd_[o] - rate : gd_[o];   // the other grain's delay this same sample
            const bool lock = !(glitch > 0.0f && rng.uni() < glitch);
            if (rate > 0.0f && gd_[g] <= lo)
            {
                const float remO = std::fabs(gd_[o] - gb_[o]);
                const float want = std::clamp(2.0f * remO, 0.6f * W, 1.4f * W);
                const float a = lock ? align(gd_[g] + want, other, gd_[g] + 0.5f * want, maxD - 2.0f)
                                     : std::min(gd_[g] + want, maxD - 2.0f);
                ga_[g] = a; gb_[g] = std::max(2.0f, a - want);
                gd_[g] = ga_[g];
            }
            else if (rate < 0.0f && gd_[g] >= hi)
            {
                const float remO = std::fabs(gd_[o] - gb_[o]);
                const float want = std::clamp(2.0f * remO, 0.6f * W, 1.4f * W);
                const float a = lock ? align(2.0f, other, 2.0f, std::max(2.0f, gd_[g] - 0.5f * want))
                                     : std::max(2.0f, std::min(gd_[g] - want, 2.0f + 0.25f * want));
                ga_[g] = a; gb_[g] = std::min(maxD, a + want);
                gd_[g] = ga_[g];
            }
            else if (rate == 0.0f || gd_[g] < 2.0f || gd_[g] > maxD) { resetGrains(); return x0(); }
            const float span = std::fabs(gb_[g] - ga_[g]);
            const float ph = span > 1.0f ? std::clamp(std::fabs(gd_[g] - ga_[g]) / span, 0.0f, 1.0f) : 0.0f;
            const float w = std::sin(kPi * ph);
            const float ww = w * w;
            out += ww * read(gd_[g]);
            wsum += ww;
        }
        return out / std::max(wsum, 0.3f);
    }
    float period() const { return period_; }

private:
    void resetGrains()
    {
        gd_[0] = 2.0f + shW_; ga_[0] = 2.0f + shW_; gb_[0] = 2.0f;
        gd_[1] = 2.0f + 0.5f * shW_; ga_[1] = 2.0f + shW_; gb_[1] = 2.0f;
    }
    // A new grain starts where its delay is a whole number of periods from the other grain's, so the two overlap in
    // phase (no beating between them); the grain's own jump is inaudible because it starts at zero weight.
    // `want` = where we would like it, [lo, hi] = where it may go. No period: `want` itself.
    float align(float want, float other, float lo, float hi) const
    {
        if (period_ <= 0.0f || hi - lo < period_) return std::clamp(want, lo, hi);
        float a = other + std::round((want - other) / period_) * period_;
        while (a > hi) a -= period_;
        while (a < lo) a += period_;
        return a <= hi ? a : std::clamp(want, lo, hi);
    }
    float refinePeriod(float guess) const
    {
        const int W = std::min((int)(0.012f * fs_), 1024);
        const int g0 = (int)std::lround(guess), span = dec_ + 1;
        const int lagMax = g0 + span + 1;
        if (W + lagMax + 4 >= kLen) return guess;
        auto at = [&](int i) { return sh_[(wr_ - i) & (kLen - 1)]; };
        float bestV = 1e30f;
        int bestL = 0;
        float vals[64];
        const int n = std::min(2 * span + 3, 64);
        for (int k = 0; k < n; ++k)
        {
            const int lag = std::max(2, g0 - span - 1 + k);
            float acc = 0.0f;
            for (int j = 0; j < W; ++j) { const float df = at(j) - at(j + lag); acc += df * df; }
            vals[k] = acc;
            if (acc < bestV) { bestV = acc; bestL = k; }
        }
        if (bestL <= 0 || bestL >= n - 1) return (float)std::max(2, g0 - span - 1 + bestL);
        const float prevV = vals[bestL - 1], nextV = vals[bestL + 1];
        const float den = prevV - 2.0f * bestV + nextV;
        const float off = den > 0.0f ? 0.5f * (prevV - nextV) / den : 0.0f;
        return (float)std::max(2, g0 - span - 1 + bestL) + std::clamp(off, -0.5f, 0.5f);
    }
    float x0() const { return sh_[wr_ & (kLen - 1)]; }
    float read(float d) const
    {
        float rp = (float)wr_ - d;
        while (rp < 0.0f) rp += (float)kLen;
        const int i0 = (int)rp;
        const float fr = rp - (float)i0;
        const float a = sh_[i0 & (kLen - 1)], b = sh_[(i0 + 1) & (kLen - 1)];
        return a + fr * (b - a);
    }

    float fs_ = 48000.0f, shW_ = 1920.0f;
    float sh_[kLen];
    uint32_t wr_ = 0;
    float gd_[2] = {}, ga_[2] = {}, gb_[2] = {};
    float decBuf_[kDecLen];
    int dec_ = 4, decW_ = 0, decN_ = 0, decSince_ = 0, misses_ = 0;
    float decAcc_ = 0.0f, period_ = 0.0f;
};

// ================================================================================================================
// CHORDS: one read tap moving at the pitch ratio; when it runs out of room it splices to a point about 22 ms away,
// chosen by normalised cross-correlation within +-11 ms (so a steady tone, a chord or a loop keeps its phase across
// the splice) and crossfaded over 10 ms (shorter for big ratios, so the old tap never reads the future).
// ================================================================================================================
class Splice
{
public:
    static constexpr int kLen = 32768;

    void prepare(float fs)
    {
        fs_ = fs;
        J_ = 0.022f * fs;
        S_ = std::min((int)(0.011f * fs), 2048);
        cs_ = std::max(1, (int)std::lround(fs / 24000.0f));
        Ln_ = std::max(16, (int)(0.008f * fs) / cs_);
        xfBase_ = 0.010f * fs;
        reset();
    }
    void reset()
    {
        std::memset(buf_, 0, sizeof(buf_));
        wr_ = 0;
        d_ = 0.5f * J_ + (float)S_ + 8.0f;
        dOld_ = d_;
        fading_ = false; xfPos_ = 0.0f; xfStep_ = 0.1f;
    }
    void write(float x) { buf_[wr_ & (kLen - 1)] = x; }
    void advance() { ++wr_; }

    float process(float r, float glitch, Rng& rng)
    {
        const float rate = r - 1.0f;
        const float maxD = (float)kLen - (float)(S_ + Ln_ * cs_ + 16);
        d_ -= rate;
        if (fading_) dOld_ -= rate;
        float xf = xfBase_ / std::max(1.0f, std::fabs(rate));
        xf = std::max(xf, 0.0025f * fs_);
        if (glitch > 0.0f) xf = std::max(8.0f, xf * (1.0f - 0.92f * glitch));
        const float dLo = std::max(4.0f, rate * xf + 4.0f);
        const float dHi = J_ + (float)S_ + 8.0f;
        if (!fading_)
        {
            if (rate > 0.0f && d_ < dLo) splice(+1, xf, glitch, rng);
            else if (rate < 0.0f && d_ > std::max(dHi, dLo + J_)) splice(-1, xf, glitch, rng);
            else if (d_ < 2.0f || d_ > maxD) d_ = std::clamp(d_, 2.0f, maxD);
        }
        float y = read(d_);
        if (fading_)
        {
            xfPos_ += xfStep_;
            if (xfPos_ >= 1.0f || dOld_ < 2.0f || dOld_ > maxD) fading_ = false;
            else
            {
                const float a = 0.5f - 0.5f * std::cos(kPi * xfPos_);
                y = a * y + (1.0f - a) * read(dOld_);
            }
        }
        return y;
    }
    float delay() const { return d_; }

private:
    void splice(int dir, float xf, float glitch, Rng& rng)
    {
        const float jump = (float)dir * J_;
        int best = 0;
        if (!(glitch > 0.0f && rng.uni() < glitch))
        {
            // reference: the waveform just behind the old tap; candidates: the same span behind the new tap
            const int p0 = (int)wr_ - (int)std::floor(d_);
            auto at = [&](int i) { return buf_[(uint32_t)i & (kLen - 1)]; };
            float eRef = 0.0f;
            for (int i = 0; i < Ln_; ++i) { const float v = at(p0 - i * cs_); eRef += v * v; }
            if (eRef > 1e-9f)
            {
                const int base = (int)std::lround(jump);
                float bestScore = -1e30f;
                // coarse search on the decimated grid
                for (int k = -S_; k <= S_; k += cs_)
                {
                    const int q = p0 - (base + k);
                    float dot = 0.0f, e = 0.0f;
                    for (int i = 0; i < Ln_; ++i)
                    {
                        const float c = at(q - i * cs_);
                        dot += c * at(p0 - i * cs_);
                        e += c * c;
                    }
                    const float sc = dot / std::sqrt(e + 1e-9f);
                    if (sc > bestScore) { bestScore = sc; best = k; }
                }
                // fine search around it at the full rate
                if (cs_ > 1)
                {
                    const int c0 = best;
                    for (int k = c0 - cs_ + 1; k <= c0 + cs_ - 1; ++k)
                    {
                        if (k == c0 || k < -S_ || k > S_) continue;
                        const int q = p0 - (base + k);
                        float dot = 0.0f, e = 0.0f;
                        for (int i = 0; i < Ln_; ++i)
                        {
                            const float c = at(q - i * cs_);
                            dot += c * at(p0 - i * cs_);
                            e += c * c;
                        }
                        const float sc = dot / std::sqrt(e + 1e-9f);
                        if (sc > bestScore) { bestScore = sc; best = k; }
                    }
                }
            }
        }
        else
            best = (int)(rng.bi() * (float)S_);
        dOld_ = d_;
        d_ = std::max(2.0f, d_ + jump + (float)best);
        fading_ = true;
        xfPos_ = 0.0f;
        xfStep_ = 1.0f / std::max(1.0f, xf);
    }
    // 4-point Hermite read at a fractional delay
    float read(float d) const
    {
        const double rp = (double)wr_ - (double)d;
        const double fl = std::floor(rp);
        const int i = (int)(int64_t)fl;
        const float t = (float)(rp - fl);
        auto at = [&](int k) { return buf_[(uint32_t)k & (kLen - 1)]; };
        const float xm1 = at(i - 1), x0 = at(i), x1 = at(i + 1), x2 = at(i + 2);
        const float c1 = 0.5f * (x1 - xm1);
        const float c2 = xm1 - 2.5f * x0 + 2.0f * x1 - 0.5f * x2;
        const float c3 = 0.5f * (x2 - xm1) + 1.5f * (x0 - x1);
        return ((c3 * t + c2) * t + c1) * t + x0;
    }

    float fs_ = 48000.0f, J_ = 1056.0f, xfBase_ = 480.0f;
    int S_ = 528, cs_ = 2, Ln_ = 192;
    float buf_[kLen];
    uint32_t wr_ = 0;
    float d_ = 0.0f, dOld_ = 0.0f, xfPos_ = 0.0f, xfStep_ = 0.1f;
    bool fading_ = false;
};

// ================================================================================================================
class Engine
{
public:
    Engine() { for (auto& a : loop_) a.store(-1.0f, std::memory_order_relaxed); }

    void prepare(float fs)
    {
        fs_ = fs > 1000.0f ? fs : 48000.0f;
        classic_.prepare(fs_);
        chords_.prepare(fs_);
        detL_.prepare(fs_);
        detR_.prepare(fs_);
        fadeStep_ = 1.0f / (0.010f * fs_);
        zipA_ = std::exp(-(float)kCtl / (0.002f * fs_));
        smA_ = std::exp(-(float)kCtl / (0.015f * fs_));
        reset();
    }

    void reset()
    {
        classic_.reset(); chords_.reset(); detL_.reset(); detR_.reset();
        rng_.seed(0x5A00F00Du);
        brng_.seed(0xB3A7u);
        ctlCount_ = 0;
        const float t = n127(cur_.kick ? 127.0f : cur_.treadle);
        pos_ = t; spY_ = t; spV_ = 0.0f;
        semis_ = semisEnd_ = semisStep_ = 0.0f;
        zip_ = 0.0f; qPrev_ = 0.0f;
        gWet_ = gWetEnd_ = gWetStep_ = 0.0f;
        gDry_ = gDryEnd_ = gDryStep_ = 0.0f;
        firstCtl_ = true;
        shMix_ = 0.0f;
        engFade_ = 1.0f; engNow_ = cur_.engine; engPrev_ = cur_.engine;
        engageFade_ = cur_.engage ? 1.0f : 0.0f;
        wasBypassed_ = false;
        lpL_ = lpR_ = lp2L_ = lp2R_ = 0.0f;
        held_ = 0.5f; lastCycle_ = -1; freePpq_ = 0.0;
        loopPrevSlot_ = -1;
        sagOff_ = sagTgt_ = 0.0f; sagDrop_ = 0; sagTimer_ = 0;
        flut_ = flutTgt_ = flutCents_ = 0.0f; flutTimer_ = 0;
        trkOff_ = 0.0f; trkTimer_ = 0;
        fb_ = 0.0f; holdN_ = 0; holdL_ = holdR_ = 0.0f;
    }

    void set(const Settings& s)
    {
        cur_ = s;
        if (cur_.engine != engNow_ && engFade_ >= 1.0f) { engPrev_ = engNow_; engNow_ = cur_.engine; engFade_ = 0.0f; }
    }
    // the host's transport at the start of the next block
    void setTransport(const Transport& t) { tr_ = t; }

    // ---- the Loop recorder's slots (-1 = empty). Atomics so the UI thread can save them while audio runs.
    float loopSlot(int i) const { return loop_[std::clamp(i, 0, kLoopSlots - 1)].load(std::memory_order_relaxed); }
    void setLoopSlot(int i, float v) { loop_[std::clamp(i, 0, kLoopSlots - 1)].store(v, std::memory_order_relaxed); }

    // for the tests: where the foot is (0..1 after glide and bends) and the interval playing
    float position() const { return spY_; }
    float semis() const { return semis_; }
    float classicPeriod() const { return classic_.period(); }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        const Settings& s = cur_;
        // true bypass: once the footswitch fade has finished, the output is the input, bit for bit
        if (!s.engage && engageFade_ <= 0.0f)
        {
            for (int i = 0; i < n; ++i) { const float l = inL[i], r = inR[i]; outL[i] = l; outR[i] = r; }
            const double bpm = tr_.tempoValid && tr_.bpm > 1.0 ? tr_.bpm : 120.0;
            freePpq_ += (double)n * bpm / (60.0 * (double)fs_);
            wasBypassed_ = true;
            return;
        }
        if (wasBypassed_)
        {
            classic_.reset(); chords_.reset(); detL_.reset(); detR_.reset();
            shMix_ = 0.0f; fb_ = 0.0f; wasBypassed_ = false;
        }

        const ModeDef& md = modeDef(s.mode);
        const int kind = md.kind;
        const float lvl = dbGain(s.level);
        const float cutoff = 1500.0f * std::pow(12.0f, std::clamp(s.tone, 0.0f, 100.0f) / 100.0f);
        const float lpA = 1.0f - std::exp(-2.0f * kPi * std::min(cutoff, 0.45f * fs_) / fs_);
        const bool bend = s.bend;
        const float bSplice = bend ? n127(s.bSplice) : 0.0f;
        const float bClock = bend ? n127(s.bClock) : 0.0f;
        const float bSpiral = bend ? n127(s.bSpiral) : 0.0f;
        const int holdLen = 1 + (int)(bClock * 15.0f);
        const float qStep = bClock > 0.0f ? std::pow(2.0f, -(14.0f - 10.0f * bClock)) : 0.0f;
        const float engageTarget = s.engage ? 1.0f : 0.0f;

        for (int i = 0; i < n; ++i)
        {
            if (ctlCount_ <= 0) { control(s, md, i); ctlCount_ = kCtl; }
            --ctlCount_;
            if (ctlCount_ == 0) { semis_ = semisEnd_; gWet_ = gWetEnd_; gDry_ = gDryEnd_; }
            else { semis_ += semisStep_; gWet_ += gWetStep_; gDry_ += gDryStep_; }

            const float dl = inL[i], dr = inR[i];
            float x = 0.5f * (dl + dr);
            if (bSpiral > 0.0f) x += 0.85f * bSpiral * std::tanh(fb_);
            classic_.write(x); chords_.write(x); detL_.write(x); detR_.write(x);

            float wl = 0.0f, wr = 0.0f;
            if (kind == kDetuneKind)
            {
                const float c = md.toe + (bend ? 0.3f * flutCents_ : 0.0f);
                const float rd = std::exp2(-c / 1200.0f), ru = std::exp2(c / 1200.0f);
                wl = detL_.process(rd, bSplice, rng_);
                wr = detR_.process(ru, bSplice, rng_);
                classic_.idleTracker();
                shMix_ = 1.0f;
            }
            else
            {
                const float st = semis_ + (bend ? flutCents_ * 0.01f : 0.0f);
                const bool want = std::fabs(st) > 0.001f;
                if (want || shMix_ > 0.0f)
                {
                    shMix_ = std::clamp(shMix_ + (want ? fadeStep_ : -fadeStep_), 0.0f, 1.0f);
                    const float r = std::exp2(st / 12.0f);
                    const bool fadingEng = engFade_ < 1.0f;
                    const bool needC = engNow_ == 0 || (fadingEng && engPrev_ == 0);
                    const bool needS = engNow_ == 1 || (fadingEng && engPrev_ == 1);
                    float yc = 0.0f, ys = 0.0f;
                    if (needC) { classic_.track(x); yc = classic_.shift(r, bSplice, rng_); }
                    else classic_.idleTracker();
                    if (needS) ys = chords_.process(r, bSplice, rng_);
                    const float yNow = engNow_ == 0 ? yc : ys, yOld = engPrev_ == 0 ? yc : ys;
                    wl = wr = fadingEng ? yOld + engFade_ * (yNow - yOld) : yNow;
                }
                else classic_.idleTracker();
            }
            classic_.advance(); chords_.advance(); detL_.advance(); detR_.advance();
            if (engFade_ < 1.0f) engFade_ = std::min(1.0f, engFade_ + 0.5f * fadeStep_);

            // TONE: 12 dB/oct low-pass on the shifted voice
            lpL_ += lpA * (wl - lpL_); lp2L_ += lpA * (lpL_ - lp2L_);
            lpR_ += lpA * (wr - lpR_); lp2R_ += lpA * (lpR_ - lp2R_);
            float vl = lp2L_, vr = lp2R_;
            if (bClock > 0.0f)
            {
                // the converter clock starved: sample-and-hold plus fewer bits
                if (--holdN_ <= 0)
                {
                    holdN_ = holdLen;
                    holdL_ = std::round(vl / qStep) * qStep; holdR_ = std::round(vr / qStep) * qStep;
                }
                vl = holdL_; vr = holdR_;
            }
            if (bSpiral > 0.0f) fb_ = 0.5f * (vl + vr);

            // the voice into the mix: shift modes cross from the stereo input (heel) to the voice
            float el, er;
            if (kind == kShiftKind) { el = dl + shMix_ * (vl - dl); er = dr + shMix_ * (vr - dr); }
            else { el = shMix_ * vl; er = shMix_ * vr; }
            float ol = (gDry_ * dl + gWet_ * el) * lvl;
            float orr = (gDry_ * dr + gWet_ * er) * lvl;
            if (engageFade_ != engageTarget)
                engageFade_ = engageTarget > engageFade_ ? std::min(1.0f, engageFade_ + fadeStep_)
                                                         : std::max(0.0f, engageFade_ - fadeStep_);
            if (engageFade_ < 1.0f) { ol = dl + engageFade_ * (ol - dl); orr = dr + engageFade_ * (orr - dr); }
            outL[i] = ol; outR[i] = orr;
        }
        if (engFade_ >= 1.0f && engNow_ != s.engine) { engPrev_ = engNow_; engNow_ = s.engine; engFade_ = 0.0f; }
    }

private:
    // Everything at the control rate: where the foot is, where the pitch goes, the gains, the bends.
    void control(const Settings& s, const ModeDef& md, int offset)
    {
        const float dt = (float)kCtl / fs_;
        const bool bend = s.bend;
        // ---- the motion clock: the MPC's song position while it plays, else free-running at its tempo
        const double bpm = tr_.tempoValid && tr_.bpm > 1.0 ? tr_.bpm : 120.0;
        const double qps = bpm / (60.0 * (double)fs_);   // quarter notes per sample
        double ppq;
        if (tr_.playing && tr_.ppqValid) { ppq = tr_.ppq + (double)offset * qps; freePpq_ = ppq; }
        else { freePpq_ += (double)kCtl * qps; ppq = freePpq_; }

        // ---- the treadle target
        const float base = n127(s.treadle);
        const float depth = std::clamp(s.depth, 0.0f, 100.0f) * 0.01f;
        float target = base;
        const double lenQ = (double)rateQuarters(s.rate);
        switch (s.motion)
        {
            case kMotionWave:
            {
                const double cyc = ppq / lenQ;
                const long long ci = (long long)std::floor(cyc);
                if (ci != lastCycle_) { lastCycle_ = ci; held_ = rng_.uni(); }
                target = base + depth * waveOf(s.shape, (float)(cyc - std::floor(cyc)), held_);
                break;
            }
            case kMotionSteps:
            {
                const long long len = std::clamp(s.length, 1, 8);
                const long long st = (long long)std::floor(ppq / lenQ);
                const int k = (int)(((st % len) + len) % len);
                target = base + depth * n127(s.steps[k]);
                break;
            }
            case kMotionLoop:
            {
                const double ph = ppq / lenQ;
                const float f = (float)(ph - std::floor(ph)) * (float)kLoopSlots;
                const int slot = std::clamp((int)f, 0, kLoopSlots - 1);
                if (s.rec)
                {
                    // record: every slot the playhead passes takes the treadle (skipped slots too)
                    int a = loopPrevSlot_ < 0 ? slot : loopPrevSlot_;
                    for (int guard = 0; guard < kLoopSlots; ++guard)
                    {
                        loop_[a].store(base, std::memory_order_relaxed);
                        if (a == slot) break;
                        a = (a + 1) % kLoopSlots;
                    }
                }
                else
                {
                    const float v0 = loop_[slot].load(std::memory_order_relaxed);
                    const float v1 = loop_[(slot + 1) % kLoopSlots].load(std::memory_order_relaxed);
                    if (v0 >= 0.0f) target = v1 < 0.0f ? v0 : v0 + (f - (float)slot) * (v1 - v0);
                }
                loopPrevSlot_ = slot;
                break;
            }
            default: break;
        }
        if (s.motion != kMotionLoop) loopPrevSlot_ = -1;
        if (s.kick) target = 1.0f;
        target = std::clamp(target, 0.0f, 1.0f);

        // ---- Sag (bend): a worn treadle pot, its wiper scratchy and losing contact now and then
        if (bend && s.bSag > 0.0f)
        {
            const float b = n127(s.bSag);
            if (--sagTimer_ <= 0)
            {
                sagTimer_ = 1 + (int)((0.02f + 0.08f * brng_.uni()) / dt);
                sagTgt_ = b * 0.12f * brng_.bi();
                if (brng_.uni() < 0.10f * b) sagDrop_ = 1 + (int)((0.03f + 0.09f * brng_.uni()) / dt);
            }
            sagOff_ += 0.3f * (sagTgt_ - sagOff_);
            target = std::clamp(target + sagOff_, 0.0f, 1.0f);
            if (sagDrop_ > 0) { --sagDrop_; target = 0.0f; }
        }

        // ---- RISE / FALL: the foot moves at a set speed (a full sweep in that many ms)
        if (target > pos_) pos_ = s.rise <= 0.5f ? target : std::min(target, pos_ + dt * 1000.0f / s.rise);
        else if (target < pos_) pos_ = s.fall <= 0.5f ? target : std::max(target, pos_ - dt * 1000.0f / s.fall);

        // ---- Spring (bend): the treadle on a spring; it overshoots and wobbles round where you put it
        if (bend && s.bSpring > 0.0f)
        {
            const float b = n127(s.bSpring);
            const float w = 2.0f * kPi * (7.0f - 3.0f * b);
            const float z = 1.0f - 0.9f * b;
            spV_ += dt * (w * w * (pos_ - spY_) - 2.0f * z * w * spV_);
            spY_ = std::clamp(spY_ + dt * spV_, -0.25f, 1.25f);
        }
        else { spY_ = pos_; spV_ = 0.0f; }

        // ---- CURVE, the mode's interval, QUANTIZE
        const float p = spY_ < 0.0f || spY_ > 1.0f ? spY_ : curveOf(s.curve, spY_);   // an overshoot passes straight
        float heel = md.heel, toe = md.toe;
        if (s.mode == kCustomMode) { heel = (float)s.heel; toe = (float)s.toe; }
        float tSemis = heel + p * (toe - heel);
        if (bend && s.bTracker > 0.0f)
        {
            // Tracker (bend): the interval slips an octave or a fifth now and then
            const float b = n127(s.bTracker);
            if (--trkTimer_ <= 0)
            {
                if (trkOff_ != 0.0f) { trkOff_ = 0.0f; trkTimer_ = 1 + (int)((0.15f + 1.2f * (1.0f - b) * brng_.uni()) / dt); }
                else if (brng_.uni() < 0.35f + 0.6f * b)
                {
                    static const float jumps[4] = { 12.0f, -12.0f, 7.0f, -5.0f };
                    trkOff_ = jumps[brng_.next() & 3u];
                    trkTimer_ = 1 + (int)((0.04f + 0.21f * brng_.uni()) / dt);
                }
                else trkTimer_ = 1 + (int)(0.2f / dt);
            }
            tSemis += trkOff_;
        }
        if (md.kind != kDetuneKind && s.quant != kSmooth) { tSemis = quantize(s.quant, tSemis, qPrev_); qPrev_ = tSemis; }
        else qPrev_ = std::round(tSemis);
        tSemis = std::clamp(tSemis, -48.0f, 36.0f);
        if (md.kind == kDetuneKind) tSemis = 0.0f;

        // ---- Flutter (bend): the voice's pitch wanders, up to 60 cents
        if (bend && s.bFlutter > 0.0f)
        {
            const float b = n127(s.bFlutter);
            if (--flutTimer_ <= 0) { flutTimer_ = 1 + (int)((0.08f + 0.12f * brng_.uni()) / dt); flutTgt_ = brng_.bi() * 60.0f * b; }
            flut_ += 0.25f * (flutTgt_ - flut_);
            flutCents_ = flut_;
        }
        else flutCents_ = 0.0f;

        // de-zip, then a linear ramp across the next kCtl samples (landing exactly, so the heel is exactly 0)
        if (firstCtl_) zip_ = tSemis;
        else zip_ = tSemis + zipA_ * (zip_ - tSemis);
        if (std::fabs(zip_ - tSemis) < 0.0005f) zip_ = tSemis;
        if (firstCtl_) semis_ = zip_;
        semisEnd_ = zip_;
        semisStep_ = (semisEnd_ - semis_) / (float)kCtl;

        // ---- gains
        const float mix = std::clamp(s.mix, 0.0f, 100.0f) * 0.01f;
        const float pc = std::clamp(p, 0.0f, 1.0f);
        float gw, gd;
        if (md.kind == kShiftKind) { gw = mix; gd = 1.0f - mix; }
        else if (md.kind == kHarmonyKind) { gd = 1.0f - 0.22f * mix; gw = 0.78f * mix; }
        else { gd = 1.0f - 0.32f * pc * mix; gw = 0.72f * pc * mix; }
        if (firstCtl_) { gWet_ = gw; gDry_ = gd; firstCtl_ = false; }
        gWetEnd_ = gw + smA_ * (gWet_ - gw);
        gDryEnd_ = gd + smA_ * (gDry_ - gd);
        if (std::fabs(gWetEnd_ - gw) < 1e-5f) gWetEnd_ = gw;
        if (std::fabs(gDryEnd_ - gd) < 1e-5f) gDryEnd_ = gd;
        gWetStep_ = (gWetEnd_ - gWet_) / (float)kCtl;
        gDryStep_ = (gDryEnd_ - gDry_) / (float)kCtl;
    }

    float fs_ = 48000.0f;
    Settings cur_;
    Transport tr_;
    Classic classic_;
    Splice chords_, detL_, detR_;
    Rng rng_, brng_;
    int ctlCount_ = 0;
    double freePpq_ = 0.0;
    float pos_ = 0.0f, spY_ = 0.0f, spV_ = 0.0f;
    float semis_ = 0.0f, semisEnd_ = 0.0f, semisStep_ = 0.0f, zip_ = 0.0f, qPrev_ = 0.0f;
    float zipA_ = 0.5f, smA_ = 0.8f;
    float gWet_ = 0.0f, gWetEnd_ = 0.0f, gWetStep_ = 0.0f, gDry_ = 0.0f, gDryEnd_ = 0.0f, gDryStep_ = 0.0f;
    bool firstCtl_ = true;
    float shMix_ = 0.0f, fadeStep_ = 0.002f;
    float engFade_ = 1.0f;
    int engNow_ = 1, engPrev_ = 1;
    float engageFade_ = 1.0f;
    bool wasBypassed_ = false;
    float lpL_ = 0.0f, lpR_ = 0.0f, lp2L_ = 0.0f, lp2R_ = 0.0f;
    float held_ = 0.5f;
    long long lastCycle_ = -1;
    std::atomic<float> loop_[kLoopSlots];
    int loopPrevSlot_ = -1;
    float sagOff_ = 0.0f, sagTgt_ = 0.0f;
    int sagDrop_ = 0, sagTimer_ = 0;
    float flut_ = 0.0f, flutTgt_ = 0.0f, flutCents_ = 0.0f;
    int flutTimer_ = 0;
    float trkOff_ = 0.0f;
    int trkTimer_ = 0;
    float fb_ = 0.0f;
    int holdN_ = 0;
    float holdL_ = 0.0f, holdR_ = 0.0f;
};


}  // namespace swz
