// Swoopz.cpp - Swoopz: a treadle pitch pedal for standalone MPCs, in the style of the expression-pedal pitch
// shifters guitarists rock with their foot: a TREADLE sweeps the pitch from the heel interval to the toe interval
// (octave squeals, dive bombs, harmonies that glide, detune), with the old single-note CLASSIC algorithm or the
// polyphonic CHORDS one, plus ours: glide, response curve, glissando steps, a KICK footswitch, tempo-synced MOTION
// (waves, an 8-step treadle sequencer, a loop recorder for your own treadle moves), tone, mix, level and a BENT page.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/swoop_engine.h, the parameter list in src/swoop_params.h, the defaults and programs in
// src/swoop_programs.h (all shared with the tests).
//
// Threads: built the MoodRing 0.1.3 / Scrubz way. Swoopz never calls the host (bar the preset report after a program
// pick, gc_preset_report.h), never writes its own parameters and starts no threads:
//   * LEDs are drawn by the skin straight from the footswitch parameters.
//   * prepare()/reset() can arrive on the UI thread while process() runs (host contract), so they only raise a flag
//     and the engine is reset at the start of the next block, on the audio thread.
//   * The Loop recorder's slots are saved with the project. Saving reads them as atomics; loading stages them and the
//     audio thread takes them at the start of a block (the staged-state handshake).
//
// MIDI: the MPC gives effects no MIDI, so the treadle is a parameter (TREADLE, 0..127 like the pedal's CC11) for a
// Q-Link, automation or MOTION.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "swoop_engine.h"
#include "swoop_params.h"
#include "swoop_programs.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>   // std::this_thread::yield only: Swoopz starts no threads
#include <vector>

using namespace swp;

class Swoopz : public mpc::Plugin
{
public:
    Swoopz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto choice = [&](const char* id, const char* name, std::vector<std::string> c, int idx) {
            addParam(choiceParam(id, name, std::move(c), (int)defaultValue(idx)));
        };
        auto pct = [&](const char* id, const char* name, int idx) { addParam(floatParam(id, name, 0.0f, 100.0f, defaultValue(idx), "%", 0)); };
        // param 0: LEVEL (ours; the host nudges parameter 0 on load)
        addParam(floatParam("level", "Level", -30.0f, 6.0f, defaultValue(kLevel), "dB", 1));
        // the pedal
        addParam(floatParam("treadle", "Treadle", 0.0f, 127.0f, defaultValue(kTreadle), "", 0));   // heel 0 .. toe 127
        choice("mode", "Mode", modeNames(), kMode);
        choice("engine", "Engine", engineNames(), kEngine);
        // ours
        pct("mix", "Mix", kMix);
        addParam(floatParam("rise", "Rise", 0.0f, 2000.0f, defaultValue(kRise), "ms", 0, 0.4f));
        addParam(floatParam("fall", "Fall", 0.0f, 2000.0f, defaultValue(kFall), "ms", 0, 0.4f));
        choice("curve", "Curve", curveNames(), kCurve);
        choice("quant", "Quantize", quantNames(), kQuant);
        addParam(intParam("heel", "Heel", -36, 24, (int)defaultValue(kHeel), "st"));
        addParam(intParam("toe", "Toe", -36, 24, (int)defaultValue(kToe), "st"));
        pct("tone", "Tone", kTone);
        addParam(boolParam("kick", "Kick", false));
        addParam(boolParam("engage", "Engage", defaultValue(kEngage) > 0.5f));
        // MOTION
        choice("motion", "Motion", motionNames(), kMotion);
        choice("rate", "Rate", rateNames(), kRate);
        choice("shape", "Shape", shapeNames(), kShape);
        pct("depth", "Depth", kDepth);
        addParam(boolParam("rec", "Rec", false));
        addParam(intParam("length", "Length", 1, 8, (int)defaultValue(kLength)));
        for (int k = 0; k < 8; ++k)
        {
            static const char* ids[8] = { "step1", "step2", "step3", "step4", "step5", "step6", "step7", "step8" };
            static const char* names[8] = { "Step 1", "Step 2", "Step 3", "Step 4", "Step 5", "Step 6", "Step 7", "Step 8" };
            addParam(floatParam(ids[k], names[k], 0.0f, 127.0f, defaultValue(kStep1 + k), "", 0));
        }
        // BENT page: bends on the DSP board. Plugin-only; all inert while Bend is down (the stock pedal, bit for bit).
        auto bendKnob = [&](const char* id, const char* name, int idx) { addParam(floatParam(id, name, 0.0f, 127.0f, defaultValue(idx), "", 0)); };
        bendKnob("b_sag", "Sag", kBSag);           // the treadle pot worn: a scratchy wiper that loses contact
        bendKnob("b_spring", "Spring", kBSpring);  // the treadle on a spring: it overshoots and wobbles
        bendKnob("b_splice", "Splice", kBSplice);  // the splices starved: short raw grains, the 1989 gnarl
        bendKnob("b_clock", "Clock", kBClock);     // the converter clock starved: the voice aliases
        bendKnob("b_flutter", "Flutter", kBFlutter);   // the voice's pitch wanders
        bendKnob("b_spiral", "Spiral", kBSpiral);  // the voice fed back into the shifter: spirals up or down
        bendKnob("b_tracker", "Tracker", kBTracker);   // the interval slips an octave or a fifth
        addParam(boolParam("b_bend", "Bend", false));   // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Swoopz: parameter count mismatch");
        for (int i = 0; i < numParams() && i < kNumParams; ++i)
            if (param(i).def != defaultValue(i)) mpc::log("Swoopz: parameter default mismatch");

        for (const ProgDef& p : programs()) addProgram(p.name, programValues(p));
        engine_.prepare(48000.0f);   // ready even if a host skipped prepare(); redone on the audio thread
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = get(i);
        engine_.set(toSettings(v));
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { engine_.prepare((float)newFs); resetPending_.store(true); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) engine_.reset();
        int ready = kStageReady;
        if (stage_.compare_exchange_strong(ready, kStageReading, std::memory_order_acq_rel))
        {
            for (int k = 0; k < swz::kLoopSlots; ++k) engine_.setLoopSlot(k, staged_[k]);
            stage_.store(kStageIdle, std::memory_order_release);
        }

        const int n = ctx.numFrames;
        if (ctx.numInputs < 1 || ctx.numOutputs < 1 || !ctx.inputs || !ctx.outputs) return;
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        if (!inL || !outL || n <= 0) return;
        if (!inR) inR = inL;
        if (!outR) outR = outL;

        swz::Transport t;
        t.playing = ctx.transport.playing;
        t.ppqValid = ctx.transport.ppqValid;
        t.tempoValid = ctx.transport.tempoValid;
        t.ppq = ctx.transport.ppqPos;
        t.bpm = ctx.transport.bpm;
        engine_.setTransport(t);

        if (outR == outL)
        {
            // mono output: process into a scratch right channel so the in-place contract holds for both
            for (int done = 0; done < n;)
            {
                const int blk = std::min(kChunk, n - done);
                engine_.process(inL + done, inR + done, outL + done, scratch_, blk);
                done += blk;
            }
            return;
        }
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[48];
        const int iv = (int)std::lround(v);
        switch (index)
        {
            case kLevel:
                std::snprintf(buf, sizeof buf, "%+.1f dB", (double)v);
                out = buf; return true;
            case kTreadle:
            {
                const swz::ModeDef& md = swz::modeDef(getInt(kMode));
                const float p = swz::curveOf(getInt(kCurve), v / 127.0f);
                if (md.kind == swz::kDetuneKind)
                    std::snprintf(buf, sizeof buf, "%d (%d %%)", iv, (int)std::lround(p * 100.0f));
                else
                {
                    float heel = md.heel, toe = md.toe;
                    if (getInt(kMode) == swz::kCustomMode) { heel = (float)getInt(kHeel); toe = (float)getInt(kToe); }
                    std::snprintf(buf, sizeof buf, "%d (%+.1f st)", iv, (double)(heel + p * (toe - heel)));
                }
                out = buf; return true;
            }
            case kRise: case kFall:
                if (iv <= 0) { out = "Instant"; return true; }
                std::snprintf(buf, sizeof buf, v < 1000.0f ? "%.0f ms" : "%.2f s", v < 1000.0f ? (double)v : (double)v / 1000.0);
                out = buf; return true;
            case kHeel: case kToe:
                std::snprintf(buf, sizeof buf, "%+d st", iv);
                out = buf; return true;
            case kTone:
            {
                const float hz = 1500.0f * std::pow(12.0f, std::clamp(v, 0.0f, 100.0f) / 100.0f);
                std::snprintf(buf, sizeof buf, "%.1f kHz", (double)hz / 1000.0);
                out = buf; return true;
            }
            case kMix: case kDepth:
                std::snprintf(buf, sizeof buf, "%d %%", iv);
                out = buf; return true;
            case kBSag: case kBSpring: case kBSplice: case kBClock: case kBFlutter: case kBSpiral: case kBTracker:
                if (iv <= 0) out = "Off";
                else { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(v / 127.0f * 100.0f)); out = buf; }
                return true;
            default: break;
        }
        if (index >= kStep1 && index <= kStep8)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }

    // ----- the Loop recorder's slots: saved with the project ---------------------------------------------------
    // "SWZ1" | u32 slots | f32 x slots (-1 = empty)
    void saveExtraState(std::vector<uint8_t>& out) override
    {
        out.clear();
        auto put = [&](const void* p, size_t sz) { const uint8_t* b = (const uint8_t*)p; out.insert(out.end(), b, b + sz); };
        const uint32_t magic = kMagic, ns = swz::kLoopSlots;
        put(&magic, 4); put(&ns, 4);
        for (int k = 0; k < swz::kLoopSlots; ++k) { const float f = engine_.loopSlot(k); put(&f, 4); }
    }

    void loadExtraState(const uint8_t* data, size_t size) override
    {
        uint32_t magic = 0, ns = 0;
        if (data == nullptr || size < 8) return;
        std::memcpy(&magic, data, 4); std::memcpy(&ns, data + 4, 4);
        if (magic != kMagic || ns != (uint32_t)swz::kLoopSlots || size < 8 + 4 * (size_t)ns) return;
        for (;;)
        {
            int st = stage_.load(std::memory_order_acquire);
            if (st != kStageReading && stage_.compare_exchange_weak(st, kStageWriting, std::memory_order_acq_rel)) break;
            std::this_thread::yield();
        }
        for (int k = 0; k < swz::kLoopSlots; ++k)
        {
            float f;
            std::memcpy(&f, data + 8 + 4 * (size_t)k, 4);
            staged_[k] = std::isfinite(f) ? (f < 0.0f ? -1.0f : std::min(f, 1.0f)) : -1.0f;
        }
        stage_.store(kStageReady, std::memory_order_release);
    }

private:
    static constexpr uint32_t kMagic = 0x315A5753;   // "SWZ1"
    static constexpr int kChunk = 256;

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Swoopz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('S', 'w', 'p', 'z');   // == "uid" in plugin.json
        i.version = 1000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 48000 / 10;   // the shifter's buffer: about 60 ms at most
        return i;
    }

    swz::Engine engine_;
    float scratch_[kChunk] = {};
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
    enum { kStageIdle, kStageWriting, kStageReady, kStageReading };
    float staged_[swz::kLoopSlots] = {};
    std::atomic<int> stage_{ kStageIdle };
};

GC_PLUGIN_ENTRY(Swoopz)
