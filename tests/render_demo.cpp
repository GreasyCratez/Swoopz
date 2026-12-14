// render_demo.cpp - renders docs/demo: a guitar riff and a drum-and-bass loop dry, then through Swoopz programs with
// the treadle rocked the way a foot would rock it, into one stereo WAV, so the sound can be heard before the plugin is
// installed. Uses the same engine and programs the plugin ships, at the MPC's 44.1 kHz, 96 BPM.
// Build and run (from the project folder):
//   g++ -std=c++17 -O2 -Isrc tests/render_demo.cpp -o build/render_demo && ./build/render_demo build/swoopz-demo.wav
//
// SPDX-License-Identifier: MIT
#include "swoop_engine.h"
#include "swoop_params.h"
#include "swoop_programs.h"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <functional>
#include <string>
#include <vector>

using namespace swz;
static const float FS = 44100.0f;
static const double BPM = 96.0;
using Sig = std::vector<float>;
static const float BEAT = (float)(60.0 / BPM);

// A plucked string (Karplus-Strong) with a little body, as the DSP tests use.
static void addPluck(Sig& x, int at, float note, float amp, float dur, uint32_t seed)
{
    const int len = std::max(2, (int)std::lround(FS / mtof(note)));
    std::vector<float> d((size_t)len);
    Rng g; g.seed(seed);
    for (auto& v : d) v = g.bi();
    const int n = (int)(dur * FS);
    float prev = 0.0f;
    for (int i = 0; i < n && at + i < (int)x.size(); ++i)
    {
        const size_t k = (size_t)(i % len);
        const float y = d[k];
        d[k] = 0.997f * 0.5f * (y + prev);
        prev = y;
        const float fade = i > n - 400 ? (float)(n - i) / 400.0f : 1.0f;
        x[(size_t)(at + i)] += amp * y * fade;
    }
}

// Two bars of a minor-pentatonic riff in E, eighth notes, the last note held.
static Sig riff(float bars)
{
    static const float iv[] = { 0, 0, 3, 5, 7, 5, 10, 7, 12, 10, 7, 5, 3, 5, 0, 0 };
    Sig x((size_t)(bars * 4.0f * BEAT * FS + 0.5f * FS), 0.0f);
    const int n = (int)(bars * 8.0f);
    for (int k = 0; k < n; ++k)
    {
        const int j = k % 16;
        const bool last = k == n - 1;
        addPluck(x, (int)((float)k * 0.5f * BEAT * FS), 52.0f + iv[j], 0.38f, last ? 1.6f : 0.5f * BEAT + 0.08f, 700u + (uint32_t)k * 17u);
    }
    return x;
}

// A held power chord (E5: E, B, E) for the harmony and detune programs.
static Sig chord(float dur)
{
    Sig x((size_t)(dur * FS), 0.0f);
    const float notes[] = { 52, 59, 64 };
    for (int k = 0; k < 3; ++k) addPluck(x, 0, notes[k], 0.22f, dur, 900u + (uint32_t)k * 13u);
    return x;
}

// A simple kick / snare / hat loop with a sub bass line, for the synced programs.
static Sig beat(float bars)
{
    const int n = (int)(bars * 4.0f * BEAT * FS);
    Sig x((size_t)n, 0.0f);
    Rng g; g.seed(42);
    const int eighth = (int)(0.5f * BEAT * FS);
    for (int s = 0; s * eighth < n; ++s)
    {
        const int at = s * eighth;
        const int inBar = s % 8;
        if (inBar == 0 || inBar == 3 || inBar == 5)        // kick
            for (int i = 0; i < (int)(0.25f * FS) && at + i < n; ++i)
            {
                const float t = (float)i / FS;
                x[(size_t)(at + i)] += 0.55f * std::sin(2.0f * kPi * (48.0f * t + 60.0f * (1.0f - std::exp(-t * 30.0f)) / 30.0f)) * std::exp(-t * 9.0f);
            }
        if (inBar == 2 || inBar == 6)                       // snare
            for (int i = 0; i < (int)(0.18f * FS) && at + i < n; ++i)
            {
                const float t = (float)i / FS;
                x[(size_t)(at + i)] += (0.25f * g.bi() + 0.15f * std::sin(2.0f * kPi * 190.0f * t)) * std::exp(-t * 18.0f);
            }
        for (int i = 0; i < (int)(0.04f * FS) && at + i < n; ++i)   // hat
            x[(size_t)(at + i)] += 0.06f * g.bi() * std::exp(-(float)i / FS * 120.0f);
    }
    static const float bass[] = { 40, 40, 43, 40, 45, 43, 38, 40 };   // one note a quarter, a sub line
    float ph = 0.0f;
    for (int i = 0; i < n; ++i)
    {
        const int q = (int)((float)i / (BEAT * FS));
        const float t = std::fmod((float)i / FS, BEAT);
        ph += mtof(bass[q % 8]) / FS;
        ph -= std::floor(ph);
        x[(size_t)i] += 0.20f * std::sin(2.0f * kPi * ph) * std::min(1.0f, t * 200.0f) * std::exp(-t * 2.0f);
    }
    return x;
}

static const swp::ProgDef* prog(const char* name)
{
    for (const auto& p : swp::programs()) if (std::strcmp(p.name, name) == 0) return &p;
    std::fprintf(stderr, "no program %s\n", name);
    return nullptr;
}

// A treadle move over time t (s): -1 leaves the program's own treadle alone.
using Foot = std::function<float(float)>;
static float ramp(float t, float a, float b) { return std::clamp((t - a) / (b - a), 0.0f, 1.0f); }

int main(int argc, char** argv)
{
    const char* out = argc > 1 ? argv[1] : "swoopz-demo.wav";
    std::vector<float> L, R;
    const int gap = (int)(0.5f * FS);
    auto silence = [&](int n) { L.insert(L.end(), (size_t)n, 0.0f); R.insert(R.end(), (size_t)n, 0.0f); };
    auto dry = [&](const Sig& in) { for (float v : in) { L.push_back(v); R.push_back(v); } silence(gap); };

    const Sig rf = riff(2.0f), ch = chord(4.0f), bt = beat(4.0f);
    dry(rf);
    dry(bt);

    // rock: heel for a beat, up to the toe over half a beat, hold, back down
    const Foot rock = [](float t) { return 127.0f * (ramp(t, 0.6f, 0.9f) - ramp(t, 2.4f, 2.8f) + ramp(t, 3.4f, 3.5f)); };
    const Foot slowUp = [](float t) { return 127.0f * ramp(t, 0.2f, 3.6f); };
    const Foot swell = [](float t) { return 127.0f * (ramp(t, 0.5f, 1.5f) - ramp(t, 3.0f, 3.8f)); };
    const Foot none = [](float) { return -1.0f; };

    struct Seg { const char* name; const Sig* in; Foot foot; };
    const Seg segs[] = {
        { "Init", &rf, rock },                    // octave up, rocked
        { "Rage Squeal", &rf, rock },             // two octaves up, Classic
        { "Dive Bomb", &ch, slowUp },
        { "Fifth Harmony Lead", &rf, swell },
        { "Lush Doubler", &ch, none },
        { "Sub Drop Bass", &rf, none },
        { "4 Bar Riser", &bt, none },             // MOTION, synced to the transport
        { "Step Melody", &rf, none },
        { "Trap Wobble 808", &bt, none },
        { "Tape Stop Loop", &bt, none },
        { "Bent: Gnarly 89", &rf, rock },
        { "Bent: Spiral Stairs", &ch, none },
    };
    for (const Seg& sg : segs)
    {
        const swp::ProgDef* p = prog(sg.name);
        if (!p) return 1;
        std::vector<float> v = swp::programValues(*p);
        Engine e;
        e.prepare(FS);
        e.set(swp::toSettings(v.data()));
        Transport tr; tr.playing = true; tr.ppqValid = true; tr.tempoValid = true; tr.bpm = BPM; tr.ppq = 0.0;
        const Sig& in = *sg.in;
        const int n = (int)in.size();
        std::vector<float> l((size_t)n), r((size_t)n);
        for (int i = 0; i < n; i += 128)
        {
            const int m = std::min(128, n - i);
            const float f = sg.foot((float)i / FS);
            if (f >= 0.0f) { v[swp::kTreadle] = f; e.set(swp::toSettings(v.data())); }
            e.setTransport(tr);
            e.process(in.data() + i, in.data() + i, l.data() + i, r.data() + i, m);
            tr.ppq += (double)m * BPM / (60.0 * (double)FS);
        }
        L.insert(L.end(), l.begin(), l.end()); R.insert(R.end(), r.begin(), r.end());
        silence(gap);
        std::printf("%-22s ends %5.1f s\n", sg.name, (float)L.size() / FS);
    }

    FILE* fo = std::fopen(out, "wb");
    if (!fo) return 1;
    const uint32_t frames = (uint32_t)L.size(), dataBytes = frames * 4, rate = (uint32_t)FS, byteRate = rate * 4;
    const uint16_t fmt = 1, chn = 2, align = 4, bits = 16;
    const uint32_t riffSize = 36 + dataBytes, fmtSize = 16;
    std::fwrite("RIFF", 1, 4, fo); std::fwrite(&riffSize, 4, 1, fo); std::fwrite("WAVEfmt ", 1, 8, fo);
    std::fwrite(&fmtSize, 4, 1, fo); std::fwrite(&fmt, 2, 1, fo); std::fwrite(&chn, 2, 1, fo); std::fwrite(&rate, 4, 1, fo);
    std::fwrite(&byteRate, 4, 1, fo); std::fwrite(&align, 2, 1, fo); std::fwrite(&bits, 2, 1, fo);
    std::fwrite("data", 1, 4, fo); std::fwrite(&dataBytes, 4, 1, fo);
    float pk = 0.0f;
    for (uint32_t i = 0; i < frames; ++i)
    {
        pk = std::max(pk, std::max(std::fabs(L[i]), std::fabs(R[i])));
        const int16_t a = (int16_t)std::lround(std::clamp(L[i], -1.0f, 1.0f) * 32767.0f);
        const int16_t b = (int16_t)std::lround(std::clamp(R[i], -1.0f, 1.0f) * 32767.0f);
        std::fwrite(&a, 2, 1, fo); std::fwrite(&b, 2, 1, fo);
    }
    std::fclose(fo);
    std::printf("wrote %s: %.1f s, peak %.2f\n", out, (float)frames / FS, pk);
    return 0;
}
