# -*- coding: utf-8 -*-
"""[v2121-t31-combo] 40-thread true-sync CSR + us4 + multi-batch verification.

Covers every T31 change on ops/radius/v2121-t31-combo:
  1. C6-2: DD=2 with k in {1, 2, 3, 4, 8, 16, 32} (qInO0 split + kAny >= 1)
  2. M5-2: shHist 40-core sharded hist reduction (C>=256, C%8==0, !useHalo)
           + useHalo=1 path (c4 DD=2 k=64) + C<256 fallback (c3-f16-n4k C=144)
  3. M2(a): vecOut0 vectorized S6 out[0] fill (rowB*kk8 <= 2048) + scalar fallback (rowB*kk8 > 2048)
  4. M1 + f16s: DD=2/3, FP16/FP32, ignSame=0/1, same=0/1, hot=0/1
  5. us4 rollback: c1/c2/c7/c8 shapes (single-batch & multi-batch seg, n%64==0 and n%64!=0, fp16/fp32)
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2121-t31-combo'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2121_verify_out')
os.makedirs(OUTD, exist_ok=True)

AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

# Reuse SORT_STUB & PROBE_STUB from _run_v2120_child.py
CHILD_PY = os.path.join(ROOT, 'build', 'v2120_verify_fp16', '_run_v2120_child.py')
spec2 = importlib.util.spec_from_file_location('_child2120', CHILD_PY)
ch = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(ch)

DRV_CSR = ch.DRV

DRV_US4 = r'''
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <vector>
#include <string>

static void fill_pts(std::vector<float> &v, int64_t n, int d, uint32_t seed) {
    v.resize((size_t)(n * d));
    uint32_t s = seed;
    for (int64_t i = 0; i < n * d; ++i) {
        s = s * 1664525u + 1013904223u;
        v[(size_t)i] = (float)(s & 0xFFFFu) * (1.0f / 65536.0f);
    }
}

static void pack_pts(const std::vector<float> &src, std::vector<uint8_t> &dst, bool fp16) {
    if (!fp16) {
        dst.resize(src.size() * sizeof(float));
        std::memcpy(dst.data(), src.data(), dst.size());
    } else {
        dst.resize(src.size() * sizeof(uint16_t));
        uint16_t *p = reinterpret_cast<uint16_t *>(dst.data());
        for (size_t i = 0; i < src.size(); ++i) { p[i] = half_quant(src[i]); }
    }
}

static bool run_us4_case(const char *name, int64_t n, int64_t m, int d, int64_t k,
                         float rr, bool fp16, bool ign, int bx, int by, int bn) {
    std::vector<float> xf, yf;
    fill_pts(xf, n, d, 1337u + (uint32_t)n + (uint32_t)(m * 7));
    fill_pts(yf, m, d, 7331u + (uint32_t)m + (uint32_t)(k * 13));
    std::vector<uint8_t> xb, yb;
    pack_pts(xf, xb, fp16);
    pack_pts(yf, yb, fp16);

    std::vector<int64_t> px((size_t)(bx + 1), 0), py((size_t)(by + 1), 0);
    for (int i = 0; i <= bx; ++i) px[(size_t)i] = n * i / bx;
    for (int i = 0; i <= by; ++i) py[(size_t)i] = m * i / by;

    const bool seg = (bx > 1 || by > 1);
    std::vector<int64_t> oRef((size_t)(m * k * 2 + 16), -999);
    std::vector<int64_t> oVec((size_t)(m * k * 2 + 16), -999);
    int64_t *r0 = (int64_t *)((((uintptr_t)oRef.data()) + 63u) & ~(uintptr_t)63u);
    int64_t *v0 = (int64_t *)((((uintptr_t)oVec.data()) + 63u) & ~(uintptr_t)63u);

    // Golden reference (matches platform contract: full-n circular scan from px[min(b,bx-1)])
    for (int64_t b = 0; b < by; ++b) {
        const int64_t yb0 = py[(size_t)b], yb1 = py[(size_t)(b + 1)];
        const int64_t xb_idx = (b < bx) ? b : (bx - 1);
        const int64_t xb0 = seg ? px[(size_t)xb_idx] : 0;
        for (int64_t qi = yb0; qi < yb1; ++qi) {
            int64_t cnt = 0;
            float qv[3] = {0, 0, 0};
            for (int t = 0; t < d; ++t) {
                qv[t] = fp16 ? ref_half(reinterpret_cast<const uint16_t *>(yb.data())[qi * d + t])
                             : reinterpret_cast<const float *>(yb.data())[qi * d + t];
            }
            for (int pass = 0; pass < 2 && cnt < k; ++pass) {
                const int64_t jlo = (pass == 0) ? xb0 : 0;
                const int64_t jhi = (pass == 0) ? n : xb0;
                for (int64_t j = jlo; j < jhi && cnt < k; ++j) {
                    if (ign && j == qi) continue;
                    float d2 = 0.0f;
                    for (int t = 0; t < d; ++t) {
                        float xv = fp16 ? ref_half(reinterpret_cast<const uint16_t *>(xb.data())[j * d + t])
                                        : reinterpret_cast<const float *>(xb.data())[j * d + t];
                        float df = xv - qv[t];
                        d2 += df * df;
                    }
                    if (d2 <= rr * rr) {
                        r0[qi * k + cnt] = qi;
                        r0[m * k + qi * k + cnt] = j;
                        ++cnt;
                    }
                }
            }
            for (; cnt < k; ++cnt) {
                r0[qi * k + cnt] = -1;
                r0[m * k + qi * k + cnt] = -1;
            }
        }
    }

    int smOk = 0;
    for (int bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        a.m = m; a.k = k; a.by = by; a.bx = bx; a.n = n;
        a.q0 = m * bid / bn; a.q1 = m * (bid + 1) / bn;
        a.r2 = rr * rr; a.r = rr; a.ignSame = ign;
        a.x = xb.data(); a.y = yb.data();
        a.px = px.data(); a.py = py.data();
        a.seg = seg; a.probe = false; a.bhead = false;
        a.o0 = v0; a.o1 = v0 + (size_t)(m * k);
        a.qblk = 0; a.n0 = 0; a.head = 0; a.bn = bn; a.bid = bid;

        bool done = false;
        if (!a.seg) {
            if (d == 2) {
                done = fp16 ? RadiusSmallDirect<2, true>(a, a.q0, a.q1, 0, n, 0, n, true)
                            : RadiusSmallDirect<2, false>(a, a.q0, a.q1, 0, n, 0, n, true);
            } else {
                done = fp16 ? RadiusSmallDirect<3, true>(a, a.q0, a.q1, 0, n, 0, n, true)
                            : RadiusSmallDirect<3, false>(a, a.q0, a.q1, 0, n, 0, n, true);
            }
            if (done) ++smOk;
        }
        if (!done) {
            if (d == 2) {
                if (fp16) RadiusRunRange<2, true>(a); else RadiusRunRange<2, false>(a);
            } else {
                if (fp16) RadiusRunRange<3, true>(a); else RadiusRunRange<3, false>(a);
            }
        }
    }

    int64_t diff = 0;
    for (int64_t i = 0; i < m * k * 2; ++i) {
        if (r0[i] != v0[i]) ++diff;
    }
    std::printf("US4 %-18s n=%-5lld m=%-4lld d=%d k=%-2lld f16=%d seg=%d(%d/%d) bn=%-2d smOk=%d/%d diff=%lld %s\n",
                name, (long long)n, (long long)m, d, (long long)k, (int)fp16, (int)seg, bx, by, bn,
                smOk, bn, (long long)diff, diff == 0 ? "PASS" : "FAIL");
    return diff == 0;
}

int main() {
    bool ok = true;
    ok &= run_us4_case("c1-f32-n256",  256, 75, 3, 32, 0.35f, false, false, 1, 1, 15);
    ok &= run_us4_case("c1-f32-n300",  300, 75, 3, 32, 0.35f, false, true,  1, 1, 15);
    ok &= run_us4_case("c7-f16-n256",  256, 75, 3, 32, 0.35f, true,  false, 1, 1, 15);
    ok &= run_us4_case("c7-f16-n300",  300, 75, 3, 32, 0.35f, true,  true,  1, 1, 15);
    ok &= run_us4_case("c2-seg-f32",   512, 48, 2, 16, 0.25f, false, false, 4, 4, 16);
    ok &= run_us4_case("c2-seg-ign",   512, 48, 2, 16, 0.25f, false, true,  4, 4, 16);
    ok &= run_us4_case("c8-seg-f16",   512, 48, 2, 16, 0.25f, true,  false, 1, 4, 16);
    ok &= run_us4_case("c8-seg-bx4",   512, 48, 2, 16, 0.25f, true,  false, 4, 4, 16);
    return ok ? 0 : 1;
}
'''

def compile_tu(tag, vec, drv):
    with io.open(os.path.join(ROOT, 'build', 'v2098_us4', 'shim2098.h'), encoding='utf-8') as f:
        shim = f.read()
    if vec:
        for pat in ('static unsigned char g_vec_ub', 'static long long g_n_', 'static long g_wrm'):
            shim = shim.replace(pat, 'static thread_local ' + pat[len('static '):])
        shim += ch.SORT_STUB
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// auto-gen v2121_verify %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// scalar ref',
        '#define RADIUS_PROBE 1' if vec else '',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('Compile failed: %s' % tag)
    print('  Compile OK: %s.exe' % tag)
    return exe

# (name, n, m, d, k, r, f16, ign, same, hot, expect_csr)
CSR_CASES = [
    # --- C6-2: DD=2 small k in {1,2,3,4,8,16,32} (triggers qInO0 split & kAny >= 1) ---
    ('c6-k1-fb',     4096, 4096, 2,  1, 0.1200, 0, 0, 0, 0, 0),  # gO=32KB < a0 -> clean fallback
    ('c6-k2-fb',     4096, 4096, 2,  2, 0.1200, 0, 0, 0, 0, 0),  # gO=64KB < a0 -> clean fallback
    ('c6-k3-fb',     4096, 4096, 2,  3, 0.1200, 0, 0, 0, 0, 0),  # gO=96KB < a0 -> clean fallback
    ('c6-k1-m16k',   4096,16384, 2,  1, 0.1200, 0, 0, 0, 0, 1),  # gO=128KB >= a0 -> kAny + qInO0 split
    ('c6-k2-m16k',   4096,16384, 2,  2, 0.1200, 0, 0, 0, 0, 1),  # gO=256KB >= a0 -> kAny + qInO0 split
    ('c6-k3-m16k',   4096,16384, 2,  3, 0.1200, 0, 0, 0, 0, 1),  # gO=384KB >= a0 -> kAny + qInO0 split
    ('c6-k4-d2',     4096, 4096, 2,  4, 0.1200, 0, 0, 0, 0, 1),
    ('c6-k8-d2',     4096, 4096, 2,  8, 0.1200, 0, 0, 0, 0, 1),
    ('c6-k16-d2',    6144, 4096, 2, 16, 0.1200, 0, 0, 0, 0, 1),
    ('c6-k32-d2',    6144, 4096, 2, 32, 0.1200, 0, 0, 0, 0, 1),
    ('c6-k8-ign',    4096, 4096, 2,  8, 0.1200, 0, 1, 1, 0, 1),
    # --- M5-2: shHist (!useHalo, C>=256, C%8==0) ---
    ('c3-f16-k64',  16384, 1252, 2, 64, 0.1260, 1, 0, 0, 0, 1),
    ('c3-f16-k24',  16384, 8192, 2, 24, 0.1260, 1, 0, 0, 0, 1),
    ('c3-f16-n4k',   4096,  512, 2, 16, 0.1260, 1, 0, 0, 0, 1),  # C=144 < 256 -> fallback hist
    ('c5-d3-f16',   61440, 5120, 3, 64, 0.1000, 1, 0, 0, 0, 1),  # C=1728 -> shHist
    ('c5-d3-f32',   61440, 5120, 3, 64, 0.1000, 0, 0, 0, 0, 1),  # C=1728 -> shHist
    # --- M2(a) + M1 + useHalo: c4 DD=2 f32 k=64 ---
    ('c4-d2-k64',   20480, 4096, 2, 64, 0.1260, 0, 0, 0, 0, 1),
    ('c4-d2-dense', 20480, 4096, 2, 64, 0.2500, 0, 0, 0, 0, 1),
    ('c4-d2-hot',   20480, 4096, 2, 64, 0.1260, 0, 0, 0, 1, 1),
    ('c4-d2-ign',   20480, 4096, 2, 64, 0.1260, 0, 1, 1, 0, 1),
    # --- Fallback consistency ---
    ('fb-small-m',  61440,  256, 3, 64, 0.1000, 0, 0, 0, 0, 0),
]

def main():
    print('=== [v2121-t31-combo] Build binaries ===')
    exeA = compile_tu('csr_A', False, DRV_CSR)
    exeB = compile_tu('csr_B', True,  DRV_CSR)
    exeU = compile_tu('us4_B', True,  DRV_US4)

    fails = []
    print('\n=== 1. US4 + Multi-batch Seg Verification ===')
    pu = subprocess.run([exeU], capture_output=True, text=True, encoding='utf-8', errors='replace')
    print(pu.stdout.rstrip())
    if pu.returncode != 0:
        if pu.stderr: print('STDERR:', pu.stderr)
        fails.append('us4 verification failed')

    print('\n=== 2. 40-Thread True-Sync CSR Verification (18 cases) ===')
    for (name, n, m, d, k, r, f16, ign, same, hot, exp_csr) in CSR_CASES:
        outA = os.path.join(OUTD, '%s_A.bin' % name)
        outB = os.path.join(OUTD, '%s_B.bin' % name)
        args = [str(n), str(m), str(d), str(k), '%.6f' % r, str(f16), str(ign), str(same), str(hot)]
        pA = subprocess.run([exeA, outA] + args, capture_output=True, text=True, encoding='utf-8', errors='replace')
        pB = subprocess.run([exeB, outB] + args, capture_output=True, text=True, encoding='utf-8', errors='replace')
        if pA.returncode != 0 or pB.returncode != 0:
            print('  %-14s EXEC FAIL rcA=%d rcB=%d errB=%s' % (name, pA.returncode, pB.returncode, (pB.stderr or '').strip()))
            fails.append(name + ':exec')
            continue
        bA = open(outA, 'rb').read()
        bB = open(outB, 'rb').read()
        eq = (bA == bB)
        csr_line = ''
        for ln in (pB.stdout or '').splitlines():
            if ln.startswith('CSR '):
                csr_line = ln
        ok_cnt = -1
        unw0 = unw1 = viol = -1
        for tok in csr_line.split():
            if tok.startswith('ok='): ok_cnt = int(tok.split('=')[1])
            elif tok.startswith('unwritten0='): unw0 = int(tok.split('=')[1])
            elif tok.startswith('unwritten1='): unw1 = int(tok.split('=')[1])
            elif tok.startswith('viol='): viol = int(tok.split('=')[1])
        exp_ok = 40 if exp_csr else 0
        passed = eq and (ok_cnt == exp_ok) and (unw0 == 0) and (unw1 == 0) and (viol == 0)
        print('  %-14s n=%-5d m=%-4d d=%d k=%-2d f16=%d ign=%d A==B:%-5s ok=%2d/40 unw=%d/%d viol=%d %s' % (
            name, n, m, d, k, f16, ign, str(eq), ok_cnt, unw0, unw1, viol, 'PASS' if passed else 'FAIL'))
        if not passed:
            fails.append('%s(eq=%s,ok=%d/%d,unw=%d/%d,viol=%d)' % (name, eq, ok_cnt, exp_ok, unw0, unw1, viol))

    print('\n=== SUMMARY ===')
    if fails:
        print('RESULT: FAIL (%d): %s' % (len(fails), ', '.join(fails)))
        sys.exit(1)
    else:
        print('RESULT: PASS (all us4 + 18 CSR 40-thread cases byte-exact, 0 violations)')
        sys.exit(0)

if __name__ == '__main__':
    main()