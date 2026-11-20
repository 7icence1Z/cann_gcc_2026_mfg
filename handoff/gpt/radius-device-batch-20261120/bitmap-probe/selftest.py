#!/usr/bin/env python3
"""Run the generated branch with explicit idealized host primitives; NOT an ACL simulator."""
import pathlib
import subprocess
import sys
import tempfile

import gen_probe

PREAMBLE = r"""
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <cassert>
#include <type_traits>
alignas(32) unsigned char ub[65536];
enum class TPosition { VECCALC };
enum class CMPMODE { GE, LE };
constexpr int PIPE_ALL = 0, PIPE_V = 1;
template<int> void PipeBarrier() {}
template<typename T> struct LocalTensor {
    uint32_t base, n;
    LocalTensor(TPosition, uint32_t a, uint32_t k): base(a), n(k) {
        assert((base % 32) == 0 && base + n * sizeof(T) <= sizeof(ub));
    }
    void SetValue(int32_t i, T v) {
        assert(i >= 0 && (uint32_t)i < n);
        memcpy(ub + base + i * sizeof(T), &v, sizeof(T));
    }
    T GetValue(int32_t i) {
        assert(i >= 0 && (uint32_t)i < n);
        T v; memcpy(&v, ub + base + i * sizeof(T), sizeof(T)); return v;
    }
    template<typename U> LocalTensor<U> ReinterpretCast() {
        return LocalTensor<U>(TPosition::VECCALC, base, n * sizeof(T) / sizeof(U));
    }
};
void CompareScalar(LocalTensor<uint8_t> dst, LocalTensor<float> src,
                   float s, CMPMODE mode, uint32_t n) {
    assert(n % 64 == 0 && dst.n >= n);
    for (uint32_t i = 0; i < n / 8; i++) {
        uint8_t bits = 0;
        for (int b = 0; b < 8; b++) {
            const float val = src.GetValue(i * 8 + b);
            const bool keep = mode == CMPMODE::LE ? val <= s : val >= s;
            bits |= (uint8_t)keep << b;
        }
        dst.SetValue(i, bits);
    }
}
void And(LocalTensor<uint32_t> d, LocalTensor<uint32_t> a, LocalTensor<uint32_t> b, int32_t n) {
    for (int32_t i = 0; i < n; i++) d.SetValue(i, a.GetValue(i) & b.GetValue(i));
}
struct GatherMaskParams { int a,b,c,d; };
void GatherMask(LocalTensor<int32_t> d, LocalTensor<int32_t> s, LocalTensor<uint32_t> b,
                bool normal, uint32_t n, GatherMaskParams, uint64_t& k) {
    assert(normal && n % 64 == 0);
    k = 0;
    for (uint32_t i = 0; i < n; i++) {
        if ((b.GetValue(i / 32) >> (i % 32)) & 1) d.SetValue(k++, s.GetValue(i));
    }
}
static int64_t p0[12160];
static int32_t p1[12160];
static void test() {
    constexpr uint32_t mode = 23, m = 190, kk = 64, NB = 2048, oM8 = 0, oBMP = 8192;
    LocalTensor<float> d2(TPosition::VECCALC, 10240, NB);
    LocalTensor<float> c0(TPosition::VECCALC, 18432, NB);
    LocalTensor<float> c1(TPosition::VECCALC, 26624, NB);
    LocalTensor<int32_t> sl(TPosition::VECCALC, 34816, NB);
    LocalTensor<int32_t> ixs(TPosition::VECCALC, 43008, NB);
    for (int32_t j = 0; j < (int32_t)NB; ++j) ixs.SetValue(j, j);
"""
POSTAMBLE = r"""
}
int main() {
    test();
    static int32_t converted[5 * 2049];
    for (int i = 0; i < 5 * 2049; ++i) converted[i] = p0[i];
    assert(memcmp(converted, p1, sizeof(converted)) == 0);
    return fwrite(p0, sizeof(*p0), 5 * 2049, stdout) == 5 * 2049 ? 0 : 1;
}
"""

with tempfile.TemporaryDirectory() as t:
    p = pathlib.Path(t)
    subprocess.run([sys.executable, "-c", gen_probe.DATA, t], check=True)
    p.joinpath("test.cpp").write_text(PREAMBLE + gen_probe.KERNEL + POSTAMBLE)
    subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-O2",
                    str(p / "test.cpp"), "-o", str(p / "test")], check=True)
    assert subprocess.check_output([str(p / "test")]) == (p / "bitmap_ref.bin").read_bytes()
    print("HOST_MOCK_BITEXACT 5×2049 slots; not device validation")
