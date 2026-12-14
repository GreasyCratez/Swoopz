#!/usr/bin/env python3
"""Builds and runs tests/dsp_test.cpp with the SDK's zig (native), from any folder. Exit code = the test's.
Without the SDK's zig it uses the system's c++ / g++ / clang++.

On Linux / WSL, tools/check_linux.sh also runs it under AddressSanitizer / UBSan with g++.
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
SDK = os.path.abspath(os.environ.get("MPC_SDK") or os.path.join(PROJ, "..", ".."))
TESTS = ["dsp_test"]   # tests/<name>.cpp, each built against src/ and run with no arguments


def compiler():
    for py in (os.path.join(SDK, ".sdk-tools", "zigenv", "Scripts", "python.exe"),
               os.path.join(SDK, ".sdk-tools", "zigenv", "bin", "python")):
        if os.path.isfile(py):
            return [py, "-m", "ziglang", "c++"]
    for cc in ("c++", "g++", "clang++"):
        if shutil.which(cc):
            return [cc]
    sys.exit("No zig in %s/.sdk-tools and no system C++ compiler: run `python tools/build.py examples/SimpleSynth` in"
             " the SDK once to install zig." % SDK)


def main():
    cxx = compiler()
    os.makedirs(os.path.join(PROJ, "build"), exist_ok=True)
    for name in TESTS:
        exe = os.path.join(PROJ, "build", name + (".exe" if os.name == "nt" else ""))
        subprocess.check_call(cxx + ["-std=c++17", "-O2", "-Wall", "-Wextra", "-Wshadow", "-Werror",
                                     "-I" + os.path.join(PROJ, "src"), os.path.join(PROJ, "tests", name + ".cpp"),
                                     "-o", exe])
        r = subprocess.call([exe])
        if r:
            sys.exit(r)


if __name__ == "__main__":
    main()
