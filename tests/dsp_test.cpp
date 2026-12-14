// DSP tests for src/swoop_engine.h and the factory programs in src/swoop_programs.h (no plugin framework).
// Build: python tools/run_tests.py (or tools/build_all.py). On Linux, tools/check_linux.sh runs it under ASan/UBSan.
//
// What it checks: bypass is the input bit for bit; the heel of a shift mode is the input bit for bit (no latency);
// Bend off is bit-identical whatever the bends say; every shift interval lands in tune at the toe with CLASSIC (single
// notes) and CHORDS (single notes and a three-note chord), measured in cents; harmony modes keep the dry and add the
// voice at the right interval; detune fades in two voices a few cents off; RISE / FALL glide times; KICK; CURVE;
// QUANTIZE lands on the scale; MOTION follows the MPC's song position (wave, steps) and the Loop recorder plays back
// what was recorded; engine switching and other sample rates; the defaults and every factory program level-matched
// against bypass, finite, under full scale and not silent; a 30 s fuzz; and CPU figures.
#include "swoop_engine.h"
#include "swoop_params.h"
#include "swoop_programs.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <memory>
#include <string>
#include <vector>

using namespace swz;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static float FS = 48000.0f;
static const int B = 128;
using Sig = std::vector<float>;

struct Run
{
    std::unique_ptr<Engine> e{ new Engine() };
    Sig L, R;
    Transport tr;
    bool useTransport = false;
    explicit Run(const Settings& s, float fs = FS) { e->set(s); e->prepare(fs); }
    void feed(const Sig& inl, const Settings& s, const Sig* inr = nullptr, int blk = B)
    {
        const int n = (int)inl.size();
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
        for (int i = 0; i < n; i += blk)
        {
            const int m = std::min(blk, n - i);
            e->set(s);
            if (useTransport) { e->setTransport(tr); tr.ppq += (double)m * tr.bpm / (60.0 * (double)FS); }
            e->process(inl.data() + i, (inr ? inr->data() : inl.data()) + i, L.data() + i, R.data() + i, m);
        }
    }
    static float rms(const Sig& x, int from, int to)
    {
        double s = 0;
        from = std::max(0, from); to = std::min((int)x.size(), to);
        for (int i = from; i < to; ++i) s += (double)x[(size_t)i] * x[(size_t)i];
        return (float)std::sqrt(s / std::max(1, to - from));
    }
    float rmsLR(int from, int to) const { const float a = rms(L, from, to), b = rms(R, from, to); return std::sqrt(0.5f * (a * a + b * b)); }
    float peak() const { float p = 0; for (size_t i = 0; i < L.size(); ++i) p = std::max(p, std::max(std::fabs(L[i]), std::fabs(R[i]))); return p; }
    bool finite(float lim = 1.0001f) const
    {
        for (size_t i = 0; i < L.size(); ++i)
            if (!std::isfinite(L[i]) || !std::isfinite(R[i]) || std::fabs(L[i]) > lim || std::fabs(R[i]) > lim) return false;
        return true;
    }
};

static float db(float a) { return 20.0f * std::log10(std::max(a, 1e-9f)); }
static int sec(float s) { return (int)(s * FS); }

static Sig sineSig(float hz, float amp, float dur)
{
    Sig x((size_t)sec(dur));
    for (size_t i = 0; i < x.size(); ++i) x[i] = amp * std::sin(2.0f * kPi * hz * (float)i / FS);
    return x;
}
// a bright, steady note: a few harmonics (a synth lead or a held guitar note)
static Sig noteSig(float hz, float amp, float dur)
{
    Sig x((size_t)sec(dur));
    for (size_t i = 0; i < x.size(); ++i)
    {
        const double ph = 2.0 * 3.14159265358979 * hz * (double)i / FS;
        x[i] = amp * (float)(0.6 * std::sin(ph) + 0.25 * std::sin(2 * ph + 0.3) + 0.12 * std::sin(3 * ph + 1.1) + 0.05 * std::sin(5 * ph));
    }
    return x;
}
// a plucked riff (Karplus-Strong), what a guitar or a sampled pluck looks like
static Sig riff(std::vector<float> notes, float step, float amp, float tail)
{
    Sig x((size_t)sec(step * (float)notes.size() + tail), 0.0f);
    Rng g; g.seed(7);
    for (size_t k = 0; k < notes.size(); ++k)
    {
        const float hz = mtof(notes[k]);
        const int len = std::max(2, (int)std::lround(FS / hz));
        std::vector<float> d((size_t)len);
        for (auto& v : d) v = g.bi();
        const int at = sec(step * (float)k), n = sec(step + tail);
        float prev = 0.0f;
        for (int i = 0; i < n && at + i < (int)x.size(); ++i)
        {
            const size_t j = (size_t)(i % len);
            const float y = d[j];
            d[j] = 0.996f * 0.5f * (y + prev);
            prev = y;
            x[(size_t)(at + i)] += amp * y;
        }
    }
    return x;
}

// the strongest frequency in [lo, hi] (Hann-windowed DFT sweep, then a parabola), over x[from, to)
static double peakHz(const Sig& x, int from, int to, double lo, double hi)
{
    const int n = to - from;
    std::vector<double> w((size_t)n);
    for (int i = 0; i < n; ++i) w[(size_t)i] = x[(size_t)(from + i)] * (0.5 - 0.5 * std::cos(2.0 * 3.14159265358979 * i / (n - 1)));
    auto mag = [&](double f) {
        double re = 0, im = 0;
        const double c = std::cos(2.0 * 3.14159265358979 * f / FS), s = std::sin(2.0 * 3.14159265358979 * f / FS);
        double cr = 1, ci = 0;
        for (int i = 0; i < n; ++i) { re += w[(size_t)i] * cr; im -= w[(size_t)i] * ci; const double t = cr * c - ci * s; ci = cr * s + ci * c; cr = t; }
        return std::sqrt(re * re + im * im);
    };
    const double step = FS / (double)n / 4.0;
    double best = lo, bm = -1;
    for (double f = lo; f <= hi; f += step) { const double m = mag(f); if (m > bm) { bm = m; best = f; } }
    const double a = mag(best - step), c = mag(best + step);
    const double den = a - 2 * bm + c;
    return best + (den < 0 ? 0.5 * (a - c) / den * step : 0.0);
}
// precise frequency near f0: demodulate at f0 in Hann windows (~85 ms, hop half), unwrap the phase, fit a line.
// Robust to the shifters' small grain-rate amplitude ripple, which can pull a spectral peak.
static double phaseHz(const Sig& x, int from, int to, double f0)
{
    const int W = (int)(0.085 * FS), H = W / 2;
    std::vector<double> t, ph;
    double prev = 0, off = 0;
    for (int a = from; a + W <= to; a += H)
    {
        double re = 0, im = 0;
        for (int i = 0; i < W; ++i)
        {
            const double w = 0.5 - 0.5 * std::cos(2.0 * 3.14159265358979 * i / (W - 1));
            const double arg = 2.0 * 3.14159265358979 * f0 * (double)(a + i) / FS;
            re += w * x[(size_t)(a + i)] * std::cos(arg);
            im -= w * x[(size_t)(a + i)] * std::sin(arg);
        }
        double p = std::atan2(im, re);
        if (!ph.empty()) { while (p + off - prev > 3.14159265358979) off -= 2 * 3.14159265358979; while (p + off - prev < -3.14159265358979) off += 2 * 3.14159265358979; }
        prev = p + off;
        t.push_back((a + 0.5 * W) / FS); ph.push_back(prev);
    }
    const size_t n = t.size();
    double mt = 0, mp = 0;
    for (size_t i = 0; i < n; ++i) { mt += t[i]; mp += ph[i]; }
    mt /= (double)n; mp /= (double)n;
    double num = 0, den = 0;
    for (size_t i = 0; i < n; ++i) { num += (t[i] - mt) * (ph[i] - mp); den += (t[i] - mt) * (t[i] - mt); }
    return f0 + num / den / (2.0 * 3.14159265358979);
}
static double cents(double hz, double want) { return 1200.0 * std::log2(hz / want); }
// energy in a narrow band around f (for "is the dry gone / is the voice there")
static double bandMag(const Sig& x, int from, int to, double f)
{
    double re = 0, im = 0;
    for (int i = from; i < to; ++i)
    {
        const double w = 0.5 - 0.5 * std::cos(2.0 * 3.14159265358979 * (i - from) / (to - from - 1));
        re += w * x[(size_t)i] * std::cos(2.0 * 3.14159265358979 * f * i / FS);
        im += w * x[(size_t)i] * std::sin(2.0 * 3.14159265358979 * f * i / FS);
    }
    return std::sqrt(re * re + im * im) / (0.5 * (to - from));
}

static Settings toe(int mode, int engine)
{
    Settings s; s.mode = mode; s.engine = engine; s.treadle = 127; s.rise = 0; s.fall = 0; s.tone = 100;
    return s;
}

int main()
{
    // ---- 1. bypass: the input, bit for bit
    {
        Settings s = toe(1, 1); s.engage = false; s.bend = true; s.bSpiral = 127;
        const Sig in = riff({ 52, 55, 57 }, 0.3f, 0.5f, 0.3f);
        Run r(s); r.feed(in, s);
        bool same = true;
        for (size_t i = 0; i < in.size(); ++i) if (r.L[i] != in[i] || r.R[i] != in[i]) same = false;
        CHECK(same, "bypass is not the input bit for bit");
    }
    // ---- 2. the heel of a shift mode is the input bit for bit (stereo kept, no latency)
    for (int eng = 0; eng < 2; ++eng)
    {
        Settings s; s.engine = eng; s.treadle = 0;
        const Sig l = riff({ 45, 52, 57 }, 0.3f, 0.5f, 0.3f), rr = riff({ 64, 60, 55 }, 0.3f, 0.4f, 0.3f);
        Run r(s); r.feed(l, s, &rr);
        bool same = true;
        for (size_t i = 0; i < l.size(); ++i) if (r.L[i] != l[i] || r.R[i] != rr[i]) same = false;
        CHECK(same, "engine %d: heel is not the stereo input bit for bit", eng);
    }
    // ---- 3. Bend off: bit-identical whatever the bend knobs say (every mode kind, both engines, motion on)
    for (int mode : { 0, 7, 9, 13, 19, 22 })
        for (int eng = 0; eng < 2; ++eng)
        {
            Settings a = toe(mode, eng); a.treadle = 90; a.motion = kMotionWave; a.rate = 4; a.depth = 40; a.quant = kMajor;
            a.heel = -5; a.toe = 7;
            Settings b = a;
            b.bSag = 127; b.bSpring = 90; b.bSplice = 100; b.bClock = 80; b.bFlutter = 127; b.bSpiral = 127; b.bTracker = 127;
            const Sig in = riff({ 50, 57, 62, 55 }, 0.25f, 0.5f, 0.3f);
            Run ra(a), rb(b);
            ra.feed(in, a); rb.feed(in, b);
            bool same = true;
            for (size_t i = 0; i < in.size(); ++i) if (ra.L[i] != rb.L[i] || ra.R[i] != rb.R[i]) same = false;
            CHECK(same, "mode %d engine %d: Bend off is not bit-identical", mode, eng);
        }
    // ---- 4. shift intervals in tune at the toe: CLASSIC (single notes) and CHORDS (notes and a chord)
    {
        double worstC = 0, worstS = 0, worstChord = 0;
        const int modes[] = { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9 };
        for (int mode : modes)
        {
            const float iv = modeDef(mode).toe;
            for (float hz : { 196.0f, 330.0f, 440.0f })
            {
                const double want = hz * std::pow(2.0, iv / 12.0);
                if (want < 30.0 || want > 4000.0) continue;
                const Sig in = noteSig(hz, 0.4f, 2.0f);
                for (int eng = 0; eng < 2; ++eng)
                {
                    Settings s = toe(mode, eng);
                    Run r(s); r.feed(in, s);
                    const double got = phaseHz(r.L, sec(0.6f), sec(1.9f), peakHz(r.L, sec(0.6f), sec(1.9f), want * 0.94, want * 1.06));
                    const double c = cents(got, want);
                    // the voice dominates: the dry note is gone in a shift mode
                    const double v = bandMag(r.L, sec(0.6f), sec(1.9f), want), d = bandMag(r.L, sec(0.6f), sec(1.9f), hz);
                    CHECK(std::fabs(c) < (eng == 0 ? 2.0 : 3.0), "%s %s %.0f Hz: %.2f cents", modeDef(mode).name,
                          eng ? "Chords" : "Classic", hz, c);
                    CHECK(v > 4.0 * d || std::fmod(std::fabs(iv), 12.0f) == 0.0f, "%s %s %.0f Hz: dry not gone (voice %.3f dry %.3f)", modeDef(mode).name,
                          eng ? "Chords" : "Classic", hz, v, d);
                    if (eng == 0) worstC = std::max(worstC, std::fabs(c)); else worstS = std::max(worstS, std::fabs(c));
                }
            }
            // a three-note chord through CHORDS: every note lands. A splice shifter lines its splices up with the chord's
            // shared period, and in equal temperament each note sits a little off that period, so chord notes carry a
            // small steady bias (worst ~10 cents, octave down). Single notes stay under 3 cents. DESIGN.md says so.
            if (mode <= 7)
            {
                const float chord[3] = { 220.0f, 277.18f, 329.63f };
                Sig in((size_t)sec(2.0f), 0.0f);
                for (float f : chord) { const Sig x = noteSig(f, 0.22f, 2.0f); for (size_t i = 0; i < in.size(); ++i) in[i] += x[i]; }
                Settings s = toe(mode, 1);
                Run r(s); r.feed(in, s);
                for (float f : chord)
                {
                    const double want = f * std::pow(2.0, iv / 12.0);
                    const double got = phaseHz(r.L, sec(0.6f), sec(1.9f), want);
                    const double c = cents(got, want);
                    CHECK(std::fabs(c) < 12.0, "%s chord note %.0f Hz: %.2f cents", modeDef(mode).name, f, c);
                    worstChord = std::max(worstChord, std::fabs(c));
                }
            }
        }
        std::printf("  tuning at the toe: Classic worst %.2f cents, Chords worst %.2f cents (notes), %.2f cents (chord notes)\n",
                    worstC, worstS, worstChord);
    }
    // ---- 5. harmony: dry kept, voice at the heel interval, then at the toe interval
    {
        const Sig in = noteSig(220.0f, 0.4f, 2.0f);
        for (int t : { 0, 127 })
        {
            Settings s = toe(13, 1); s.treadle = (float)t;   // 5th > b7 up
            Run r(s); r.feed(in, s);
            const double want = 220.0 * std::pow(2.0, (t ? 10.0 : 7.0) / 12.0);
            const double got = peakHz(r.L, sec(0.6f), sec(1.9f), want * 0.97, want * 1.03);
            const double dry = bandMag(r.L, sec(0.6f), sec(1.9f), 220.0), vo = bandMag(r.L, sec(0.6f), sec(1.9f), want);
            CHECK(std::fabs(cents(got, want)) < 3.0, "harmony treadle %d: voice %.2f cents", t, cents(got, want));
            CHECK(dry > 0.07 && vo > 0.05, "harmony treadle %d: dry %.3f voice %.3f", t, dry, vo);
        }
    }
    // ---- 6. detune: heel = the input bit for bit; toe = two voices, flat left and sharp right
    {
        const Sig in = sineSig(440.0f, 0.4f, 3.0f);
        Settings s = toe(19, 1); s.treadle = 0;
        Run r0(s); r0.feed(in, s);
        bool same = true;
        for (size_t i = 0; i < in.size(); ++i) if (r0.L[i] != in[i]) same = false;
        CHECK(same, "detune heel is not the input");
        s.treadle = 127; s.mix = 100;
        Run r(s); r.feed(in, s);
        // the left channel beats: dry 440 Hz plus a voice 8 cents flat (about 2 Hz apart)
        const double vl = peakHz(r.L, sec(0.5f), sec(2.9f), 432.0, 439.0), vr = peakHz(r.R, sec(0.5f), sec(2.9f), 441.0, 448.0);
        CHECK(std::fabs(cents(vl, 440.0) + 8.0) < 1.5, "detune left voice %.2f cents", cents(vl, 440.0));
        CHECK(std::fabs(cents(vr, 440.0) - 8.0) < 1.5, "detune right voice %.2f cents", cents(vr, 440.0));
    }
    // ---- 7. RISE / FALL glide, KICK, CURVE
    {
        Settings s; s.rise = 500; s.fall = 250; s.kick = true;
        Run r(s);
        s.kick = false; r.e->set(s); r.e->prepare(FS);   // start at the heel
        Sig in((size_t)sec(0.25f), 0.0f);
        s.kick = true;
        r.feed(in, s);
        const float p1 = r.e->position();
        CHECK(std::fabs(p1 - 0.5f) < 0.02f, "rise 500 ms: at 250 ms the treadle is at %.3f", p1);
        r.feed(in, s); r.feed(in, s);
        CHECK(r.e->position() == 1.0f, "kick did not reach the toe: %.3f", r.e->position());
        CHECK(std::fabs(r.e->semis() - 12.0f) < 0.01f, "toe of Oct Up is %.3f st", r.e->semis());
        s.kick = false;
        Sig q((size_t)sec(0.125f), 0.0f);
        r.feed(q, s);
        CHECK(std::fabs(r.e->position() - 0.5f) < 0.02f, "fall 250 ms: at 125 ms %.3f", r.e->position());
        CHECK(std::fabs(curveOf(kSlow, 0.5f) - 0.25f) < 1e-6f && std::fabs(curveOf(kFast, 0.5f) - 0.75f) < 1e-6f, "curves");
    }
    // ---- 8. QUANTIZE: a slow sweep through Custom -12..+12 only ever plays scale steps
    {
        Settings s; s.mode = kCustomMode; s.heel = -12; s.toe = 12; s.quant = kMajor; s.rise = 0; s.fall = 0;
        Run r(s);
        Sig in((size_t)kCtl * 64, 0.0f);
        bool ok = true;
        const float major[] = { 0, 2, 4, 5, 7, 9, 11 };
        int distinct = 0;
        float last = -99;
        for (int t = 0; t <= 127; ++t)
        {
            s.treadle = (float)t;
            r.feed(in, s);
            const float st = r.e->semis();
            const float m = std::fmod(st + 24.0f, 12.0f);
            bool onScale = false;
            for (float d : major) if (std::fabs(m - d) < 1e-4f) onScale = true;
            if (!onScale) ok = false;
            if (st != last) { ++distinct; last = st; }
        }
        CHECK(ok, "quantize major played a note off the scale");
        CHECK(distinct == 15, "quantize major over two octaves: %d steps (want 15)", distinct);
    }
    // ---- 9. MOTION follows the MPC's song position: a 1-bar ramp, 1/8 steps; and the Loop recorder
    {
        Settings s; s.motion = kMotionWave; s.shape = kRampUp; s.rate = 10; s.rise = 0; s.fall = 0;
        Run r(s);
        r.useTransport = true; r.tr.playing = true; r.tr.ppqValid = true; r.tr.tempoValid = true; r.tr.bpm = 120.0; r.tr.ppq = 0.0;
        Sig in((size_t)sec(0.5f), 0.0f);   // a quarter note at 120
        r.feed(in, s, nullptr, 256);
        CHECK(std::fabs(r.e->position() - 0.25f) < 0.01f, "1-bar ramp after one beat: %.3f", r.e->position());
        r.feed(in, s, nullptr, 256);
        CHECK(std::fabs(r.e->position() - 0.5f) < 0.01f, "1-bar ramp after two beats: %.3f", r.e->position());
        // jump the song position (the MPC loops back): the ramp follows
        r.tr.ppq = 4.0 * 7 + 3.0;
        r.feed(Sig((size_t)kCtl * 2, 0.0f), s, nullptr, kCtl);
        CHECK(std::fabs(r.e->position() - 0.75f) < 0.02f, "ramp after a locate to beat 4: %.3f", r.e->position());

        Settings t; t.motion = kMotionSteps; t.rate = 4; t.rise = 0; t.fall = 0; t.length = 4;
        const float st[8] = { 10, 100, 40, 127, 0, 0, 0, 0 };
        for (int k = 0; k < 8; ++k) t.steps[k] = st[k];
        Run q(t);
        q.useTransport = true; q.tr.playing = true; q.tr.ppqValid = true; q.tr.tempoValid = true; q.tr.bpm = 120.0; q.tr.ppq = 0.0;
        const Sig eighth((size_t)sec(0.25f) - kCtl * 4, 0.0f), bit((size_t)kCtl * 4, 0.0f);
        bool ok = true;
        for (int k = 0; k < 6; ++k)
        {
            q.feed(eighth, t, nullptr, kCtl);
            const float want = st[k % 4] / 127.0f;
            if (std::fabs(q.e->position() - want) > 0.01f) { ok = false; std::printf("    step %d at %.3f want %.3f\n", k, q.e->position(), want); }
            q.feed(bit, t, nullptr, kCtl);
        }
        CHECK(ok, "1/8 steps did not follow the song position");

        // Loop: record a treadle move over one bar, then play it back
        Settings u; u.motion = kMotionLoop; u.rate = 10; u.rise = 0; u.fall = 0; u.rec = true;
        Run l(u);
        l.useTransport = true; l.tr.playing = true; l.tr.ppqValid = true; l.tr.tempoValid = true; l.tr.bpm = 120.0; l.tr.ppq = 0.0;
        const Sig slice((size_t)sec(0.25f), 0.0f);
        const float moves[8] = { 0, 20, 127, 90, 60, 30, 110, 5 };
        for (int k = 0; k < 8; ++k) { u.treadle = moves[k]; l.feed(slice, u, nullptr, kCtl); }
        u.rec = false; u.treadle = 64;   // the knob elsewhere: playback ignores it
        bool lok = true;
        for (int k = 0; k < 8; ++k)
        {
            l.feed(Sig((size_t)sec(0.125f), 0.0f), u, nullptr, kCtl);
            const float want = moves[k] / 127.0f, got = l.e->position();
            if (std::fabs(got - want) > 0.03f) { lok = false; std::printf("    loop slot %d at %.3f want %.3f\n", k, got, want); }
            l.feed(Sig((size_t)sec(0.125f), 0.0f), u, nullptr, kCtl);
        }
        CHECK(lok, "the Loop recorder did not play back what was recorded");
    }
    // ---- 10. switching engines mid-note and other sample rates: no jumps, tuned, finite
    {
        Settings s = toe(1, 0);
        const Sig in = noteSig(220.0f, 0.4f, 3.0f);
        Run r(s);
        r.feed(Sig(in.begin(), in.begin() + sec(1.0f)), s);
        s.engine = 1;
        Sig rest(in.begin() + sec(1.0f), in.end());
        r.feed(rest, s);
        float jump = 0;
        for (size_t i = 1; i < r.L.size(); ++i) jump = std::max(jump, std::fabs(r.L[i] - r.L[i - 1]));
        CHECK(jump < 0.25f && r.finite(), "engine switch: biggest step %.3f", jump);
        for (float fs : { 44100.0f, 96000.0f })
        {
            FS = fs;
            for (int eng = 0; eng < 2; ++eng)
            {
                Settings t = toe(0, eng);
                const Sig x = noteSig(330.0f, 0.4f, 2.0f);
                Run q(t, fs); q.feed(x, t);
                const double got = peakHz(q.L, sec(0.6f), sec(1.9f), 1320 * 0.95, 1320 * 1.05);
                CHECK(std::fabs(cents(got, 1320.0)) < 3.0 && q.finite(), "%.0f Hz engine %d: 2 oct up %.2f cents", fs, eng, cents(got, 1320.0));
            }
            FS = 48000.0f;
        }
    }
    // ---- 11. bends: each one changes the sound, all bounded at full travel
    {
        const Sig in = riff({ 52, 59, 64, 55, 62 }, 0.4f, 0.5f, 0.5f);
        Settings a = toe(1, 0); a.treadle = 100; a.motion = kMotionWave; a.rate = 7;
        Run ra(a); ra.feed(in, a);
        float Settings::*bends[7] = { &Settings::bSag, &Settings::bSpring, &Settings::bSplice, &Settings::bClock,
                                       &Settings::bFlutter, &Settings::bSpiral, &Settings::bTracker };
        const char* names[7] = { "Sag", "Spring", "Splice", "Clock", "Flutter", "Spiral", "Tracker" };
        for (int k = 0; k < 7; ++k)
        {
            Settings b = a; b.bend = true; b.*bends[k] = 127.0f;
            Run rb(b); rb.feed(in, b);
            double diff = 0;
            for (size_t i = 0; i < in.size(); ++i) diff += std::fabs(rb.L[i] - ra.L[i]);
            CHECK(diff / (double)in.size() > 1e-4, "bend %s changes nothing", names[k]);
            CHECK(rb.finite(1.0f), "bend %s at full travel: out of range (peak %.2f)", names[k], rb.peak());
        }
        Settings all = a; all.bend = true;
        for (auto m : bends) all.*m = 127.0f;
        Run rall(all); rall.feed(in, all);
        CHECK(rall.finite(1.0f), "every bend at full travel: out of range (peak %.2f)", rall.peak());
    }
    // ---- 12. in-place buffers (the MPC passes the same buffer in and out)
    {
        Settings s = toe(2, 1); s.treadle = 80;
        const Sig in = riff({ 50, 57 }, 0.3f, 0.5f, 0.3f);
        Run a(s); a.feed(in, s);
        Engine* e = new Engine(); e->set(s); e->prepare(FS);
        Sig l = in, r = in;
        for (size_t i = 0; i < in.size(); i += B) { const int m = std::min(B, (int)(in.size() - i)); e->set(s); e->process(l.data() + i, r.data() + i, l.data() + i, r.data() + i, m); }
        bool same = true;
        for (size_t i = 0; i < in.size(); ++i) if (l[i] != a.L[i] || r[i] != a.R[i]) same = false;
        CHECK(same, "in-place processing differs");
        delete e;
    }
    // ---- 13. level matching against bypass, and every factory program
    {
        const Sig pl = riff({ 57, 60, 62, 64, 67, 64, 62, 60 }, 0.45f, 0.35f, 1.0f);
        Sig ch((size_t)sec(3.5f), 0.0f);
        for (float f : { 220.0f, 277.18f, 329.63f }) { const Sig x = noteSig(f, 0.16f, 3.5f); for (size_t i = 0; i < ch.size(); ++i) ch[i] += x[i]; }
        auto rel = [&](const Settings& s, const Sig& in, float* pk) {
            Run r(s); r.feed(in, s);
            if (pk) *pk = std::max(*pk, r.peak());
            return db(r.rmsLR(0, (int)in.size())) - db(Run::rms(in, 0, (int)in.size()));
        };
        auto vals = [](int k) { return swp::programValues(swp::programs()[(size_t)k]); };
        float pk = 0;
        const std::vector<float> dv = vals(0);
        const Settings d = swp::toSettings(dv.data());
        Settings dt = d; dt.treadle = 127;   // the default mode with the treadle down
        const float dp = rel(d, pl, &pk), dc = rel(d, ch, &pk), tp = rel(dt, pl, &pk), tc = rel(dt, ch, &pk);
        std::printf("  defaults vs bypass: riff %+.1f dB, chord %+.1f dB; toe down: riff %+.1f, chord %+.1f (peak %.2f)\n", dp, dc, tp, tc, pk);
        for (float x : { dp, dc, tp, tc }) CHECK(x > -2.0f && x < 2.5f, "defaults level %+.1f dB", x);
        int n = 0;
        float lo = 99, hi = -99, pmax = 0;
        for (const swp::ProgDef& p : swp::programs())
        {
            const std::vector<float> v = swp::programValues(p);
            Settings s = swp::toSettings(v.data());
            float pkp = 0;
            const float a = rel(s, pl, &pkp), b = rel(s, ch, &pkp);
            Settings sk = s; sk.kick = true;   // the treadle at the toe too
            const float c = rel(sk, pl, &pkp);
            Run r(s); r.feed(pl, s);
            std::printf("    %-24s riff %+5.1f dB  chord %+5.1f dB  kicked %+5.1f dB  peak %.2f\n", p.name, a, b, c, pkp);
            CHECK(r.finite(), "program %s not finite / over full scale", p.name);
            for (float x : { a, b, c }) CHECK(x > -5.0f && x < 4.0f, "program %s level %+.1f dB", p.name, x);
            CHECK(pkp < 0.92f, "program %s peak %.2f", p.name, pkp);
            CHECK(r.rmsLR(0, (int)pl.size()) > 1e-3f, "program %s is silent", p.name);
            lo = std::min(lo, std::min(a, std::min(b, c))); hi = std::max(hi, std::max(a, std::max(b, c))); pmax = std::max(pmax, pkp);
            ++n;
        }
        std::printf("  %d programs rendered: %+.1f .. %+.1f dB against bypass, peak %.2f\n", n, lo, hi, pmax);
        CHECK(n >= 8 + 3 && n <= 24 + 6, "program count %d", n);
        CHECK(std::string(swp::programs()[0].name) == "Init", "program 0 is not Init");
        CHECK(d.engage, "program 0 is not engaged");
    }
    // ---- 14. fuzz: random settings every few blocks, 30 s, sometimes hot input, random transport jumps
    {
        Settings s;
        std::unique_ptr<Engine> e(new Engine()); e->set(s); e->prepare(44100.0f);
        Rng g; g.seed(99);
        std::vector<float> a(512), b(512), oa(512), ob(512);
        bool ok = true;
        Transport tr; tr.tempoValid = true; tr.ppqValid = true;
        auto k127 = [&]() { return 127.0f * g.uni(); };
        for (int blk = 0; blk < 44100 * 30 / 256; ++blk)
        {
            const int m = 1 + (int)(g.uni() * 511.0f);
            if (blk % 5 == 0)
            {
                s.engage = g.uni() < 0.9f; s.level = -30.0f + 36.0f * g.uni(); s.treadle = k127();
                s.mode = (int)(kNumModes * g.uni()); s.engine = g.uni() < 0.5f; s.mix = 100 * g.uni();
                s.rise = 2000 * g.uni() * g.uni(); s.fall = 2000 * g.uni() * g.uni(); s.curve = (int)(kNumCurves * g.uni());
                s.quant = (int)(kNumQuants * g.uni()); s.heel = -36 + (int)(61 * g.uni()); s.toe = -36 + (int)(61 * g.uni());
                s.tone = 100 * g.uni(); s.kick = g.uni() < 0.2f; s.motion = (int)(kNumMotions * g.uni());
                s.rate = (int)(kNumRates * g.uni()); s.shape = (int)(kNumShapes * g.uni()); s.depth = 100 * g.uni();
                s.rec = g.uni() < 0.3f; s.length = 1 + (int)(8 * g.uni());
                for (auto& v : s.steps) v = k127();
                s.bend = g.uni() < 0.5f; s.bSag = k127(); s.bSpring = k127(); s.bSplice = k127(); s.bClock = k127();
                s.bFlutter = k127(); s.bSpiral = k127(); s.bTracker = k127();
                tr.playing = g.uni() < 0.6f; tr.bpm = 40 + 200 * g.uni();
                if (g.uni() < 0.1f) tr.ppq = 64 * g.uni();
                if (g.uni() < 0.02f) e->reset();
            }
            const float amp = g.uni() < 0.05f ? 4.0f : 0.5f * g.uni();
            const bool tonal = g.uni() < 0.5f;
            for (int j = 0; j < m; ++j)
            {
                const float t = tonal ? std::sin(0.05f * (float)(blk * 512 + j)) : g.bi();
                a[(size_t)j] = amp * t; b[(size_t)j] = amp * (tonal ? t : g.bi());
            }
            e->set(s);
            e->setTransport(tr);
            tr.ppq += (double)m * tr.bpm / (60.0 * 44100.0);
            e->process(a.data(), b.data(), oa.data(), ob.data(), m);
            const float lim = (amp <= 0.5f ? 1.0f : 4.0f) * 2.0f * dbGain(s.level) + 0.01f;
            for (int j = 0; j < m; ++j)
            {
                if (!std::isfinite(oa[(size_t)j]) || !std::isfinite(ob[(size_t)j])) ok = false;
                if (std::fabs(oa[(size_t)j]) > std::max(lim, 8.0f) || std::fabs(ob[(size_t)j]) > std::max(lim, 8.0f)) ok = false;
            }
        }
        CHECK(ok, "fuzz: non-finite or runaway output");
    }
    // ---- 15. CPU: x real time on this PC (one core), the busiest settings of each kind
    {
        struct C { const char* name; Settings s; };
        std::vector<C> cs;
        { Settings s = toe(0, 0); cs.push_back({ "Classic, 2 oct up", s }); }
        { Settings s = toe(0, 1); cs.push_back({ "Chords, 2 oct up", s }); }
        { Settings s = toe(9, 1); cs.push_back({ "Chords, dive bomb", s }); }
        { Settings s = toe(20, 1); cs.push_back({ "Detune deep", s }); }
        { Settings s = toe(1, 1); s.motion = kMotionWave; s.rate = 2; s.bend = true; s.bSpiral = 80; s.bFlutter = 60;
          s.bClock = 40; cs.push_back({ "Chords, wave, bends", s }); }
        for (auto& c : cs)
        {
            std::unique_ptr<Engine> e(new Engine()); e->set(c.s); e->prepare(48000.0f);
            std::vector<float> a(256), b(256), oa(256), ob(256);
            const int blocks = 48000 * 20 / 256;
            const auto t0 = std::chrono::steady_clock::now();
            uint32_t n = 0;
            for (int i = 0; i < blocks; ++i)
            {
                for (int j = 0; j < 256; ++j, ++n) { a[(size_t)j] = 0.3f * std::sin(0.031f * (float)n) + 0.1f * std::sin(0.047f * (float)n); b[(size_t)j] = a[(size_t)j]; }
                e->set(c.s); e->process(a.data(), b.data(), oa.data(), ob.data(), 256);
            }
            const double secs = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
            std::printf("  CPU %-22s 20 s of stereo in %.3f s (%.2f %% of one PC core)\n", c.name, secs, 100.0 * secs / 20.0);
        }
    }
    std::printf(fails ? "\n%d FAILED\n" : "\nall DSP tests passed\n", fails);
    return fails ? 1 : 0;
}
