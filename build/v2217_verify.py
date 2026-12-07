# -*- coding: utf-8 -*-
"""[v2217-c4c5-ignlane] gate -- local only, no hardware, NO SUBMIT.

Unique variable (see ops/radius/v2217-c4c5-ignlane/NOTES.md)
------------------------------------------------------------
Port of the verified `v2167-c4-ignlane` change onto `v2202-c5-cidfold`:
in the `spOK` arm of the c4 batch loop, the 13-op `ignSame` distance-domain
penalty chain (`nb*Adds(al)` + 5 wide ops + 6 `PipeBarrier<PIPE_V>`) is replaced
by a scalar single-lane mask: binary-search `ppj[0,real)` (j strictly ascending
after `RadiusSortPoolG`) for `ppj == qi`, then `dB.SetValue(ts*as+idx, 3.0e38f)`
between one `V_S` and one `S_V` flag pair.  The old chain stays verbatim as the
`r2 >= 1e29` fallback.  v2202's `as = al` (v2177) keeps the slot exact: `as == al`.

What is proven here
-------------------
P0  IDENTITY  4 upload files; the three non-variable files are byte-identical to
              v2202; `op_kernel/radius.cpp` differs by **insert-only** hunks
              (0 lines deleted/modified).  Red lines: CRLF==0, <390000 B,
              forbidden API counts unchanged / zero in code, noinline==5,
              workspace[0]==0 in host.
P0b NB BOUND  `nb` is *not* unbounded in v2202: `TbB = pcap/as` is clamped to 16
              (`if (TbB > 16) { TbB = 16; }`) **before** `nb = min(qm-q,TbB,rowBo)`.
              Pre-clamp `TbB` reaches 64 at `as=64,pcap=4096` (the lead's worry);
              post-clamp max is 16 => `int32_t pLane[16]` is exactly safe.  The
              bound is recomputed here over the real `(al, pcap)` domain.
P1  ALGEBRA   symbolic/exhaustive check that the deleted chain is *exactly*
              `dB += 1e30 iff ppj == qi` for integer-valued ppj.
P2  EXEC      the **real source text** of the new block (both arms) and of the
              untouched v2202 block are extracted by brace matching, compiled
              with g++ and executed over a full grid
              (`al` x `pcap` x `nb` x `real` x query class x r2 class x dB class x
              sentinel class).  Masks must be bit-identical; the scalar-write
              count must equal #queries present in the pool; fallback cases must
              leave dB bit-identical.
P3  NEGCTL    six mutants (inverted compare, short tail, lo=1, lane 0, weak
              poison, widened gate) must each make P2 fail.
P4  SYNC      flag-order audit on the new arm + visibility audit for `u.qif`
              (DMA + PIPE_ALL) and `u.ppj` (RadiusSortPoolG tail PIPE_ALL).
P5  UB        patch declares no `LocalTensor`/`Duplicate`; UB literals unchanged.
P6  HALO      `haloG == false` is the only assignment => `useHalo == false` =>
              the pool is always sorted before this block (the `!useHalo` guard
              on RadiusSortPoolG cannot be bypassed).

Usage: python -X utf8 -B build/v2217_verify.py [--keep]
Exit 0 == PASS.
"""
import difflib
import hashlib
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2217-c4c5-ignlane'
PAR = 'v2202-c5-cidfold'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
PARKER = os.path.join(ROOT, 'ops', 'radius', PAR, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2217_verify_out')
GXX = r'C:\mingw64\bin\g++.exe'
UPLOAD = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
ANCHOR = '                    if (spOK && a.ignSame) {'

FAIL = []


def ck(ok, name, detail=''):
    print(('  PASS  ' if ok else '  FAIL  ') + name + (('  |  ' + detail) if detail else ''))
    if not ok:
        FAIL.append(name + ((' | ' + detail) if detail else ''))


def md5(b):
    return hashlib.md5(b).hexdigest()


def strip_cpp(t):
    """Remove // and /* */ comments (good enough: the kernel has no '//' in strings)."""
    t = re.sub(r'/\*.*?\*/', '', t, flags=re.S)
    t = re.sub(r'//[^\n]*', '', t)
    return t


# ---------------------------------------------------------------- P0 identity
def p0_identity():
    print('\n=== P0  identity + insert-only diff + red lines ===')
    tot = 0
    nk = open(KERNEL, 'rb').read()
    pk = open(PARKER, 'rb').read()
    for rel in UPLOAD:
        bp = os.path.join(ROOT, 'ops', 'radius', PAR, rel)
        bn = os.path.join(ROOT, 'ops', 'radius', PKG, rel)
        a, b = open(bp, 'rb').read(), open(bn, 'rb').read()
        tot += len(b)
        print('  %-30s %7d B  %-9s md5=%s' % (rel, len(b),
              'IDENTICAL' if a == b else 'CHANGED', md5(b)[:12]))
        ck(b.count(b'\r\n') == 0 and b.count(b'\r') == 0,
           'CRLF==0 / bareCR==0: ' + rel,
           'CRLF=%d CR=%d' % (b.count(b'\r\n'), b.count(b'\r') - b.count(b'\r\n')))
        if rel == 'op_kernel/radius.cpp':
            ck(a != b, 'kernel really changed')
        else:
            ck(a == b, 'non-variable file untouched: ' + rel)
    ck(tot < 390000, 'total < 390000 B', '%d B (%.1f KB)' % (tot, tot / 1024.0))
    t, tp = nk.decode('utf-8'), pk.decode('utf-8')
    ck(t.count('{') == t.count('}'), 'braces balanced', '%d/%d' % (t.count('{'), t.count('}')))
    ck(os.path.exists(os.path.join(ROOT, 'ops', 'radius', PKG, 'NOTES.md')), 'NOTES.md exists')
    sm = difflib.SequenceMatcher(None, tp.split('\n'), t.split('\n'), autojunk=False)
    ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
    dele = sum(o[2] - o[1] for o in ops)
    ins = sum(o[4] - o[3] for o in ops)
    ck(dele == 0 and len(ops) == 2, 'diff is INSERT-ONLY, exactly 2 hunks',
       'hunks=%d  -%d/+%d lines, %+d B' % (len(ops), dele, ins, len(nk) - len(pk)))
    ck(len(nk) - len(pk) == 3154, 'kernel delta pinned at +3154 B', str(len(nk) - len(pk)))
    # ---- red lines: counts unchanged vs parent, and zero in executable text ----
    tc, pc = strip_cpp(t), strip_cpp(tp)
    for bad in ['PRINTF', 'getenv', 'Select(', 'Muls<int32_t>', 'Duplicate<int64_t>',
                'And<uint8_t>', 'And<int32_t>', 'Add<int32_t>', 'CAST_FLOOR']:
        ck(t.count(bad) == tp.count(bad) and tc.count(bad) == 0 and pc.count(bad) == 0,
           'forbidden primitive absent in code: ' + bad,
           'text %d/%d  code %d/%d' % (t.count(bad), tp.count(bad), tc.count(bad), pc.count(bad)))
    ck(t.count('noinline') == 5 == tp.count('noinline'), 'noinline == 5 unchanged',
       '%d/%d' % (t.count('noinline'), tp.count('noinline')))
    ck(t.count('SyncAll') == tp.count('SyncAll'), 'SyncAll count unchanged',
       '%d/%d' % (t.count('SyncAll'), tp.count('SyncAll')))
    pat = re.compile(r'\(float\)\(unsigned|\(float\)\(uint|\(float\)\([a-zA-Z_0-9]+\.GetValue')
    ck(len(pat.findall(t)) == len(pat.findall(tp)) == 0, 'unsigned->float cast unchanged/zero',
       '%d/%d' % (len(pat.findall(t)), len(pat.findall(tp))))
    # ---- the patch itself ----
    ck(t.count('3.0e38f') == 2 and
       'dB.SetValue((uint32_t)(ts * as + pLane[ts]), 3.0e38f)' in t,
       'scalar mask write present once (2 = code + comment)', str(t.count('3.0e38f')))
    ck(t.count('if (a.r2 < 1.0e29f) {') == 1, 'equivalence gate r2 < 1e29 present once')
    ck(t.count('Muls(tB, tB, -1.0e30f') == tp.count('Muls(tB, tB, -1.0e30f') == 2,
       'old chain kept verbatim as fallback',
       '%d/%d' % (t.count('Muls(tB, tB, -1.0e30f'), tp.count('Muls(tB, tB, -1.0e30f')))
    ck(t.count('int32_t pLane[16];') == 1, 'pLane[16] declared once')
    # host: workspace must stay exactly 0
    hp = open(os.path.join(ROOT, 'ops', 'radius', PAR, 'op_host', 'radius.cpp'), encoding='utf-8').read()
    hn = open(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp'), encoding='utf-8').read()
    ck(hn.count('currentWorkspace[0] = 0;') == 1, 'host workspace[0] == 0 (uploaded file)')
    ck(hn == hp, 'host byte-identical to v2202')
    return t, tp


# ---------------------------------------------------------------- P0b nb bound
def p0b_nb_bound(t):
    print('\n=== P0b  nb upper bound: v2202 clamps TbB to 16 *before* nb ===')
    for line in ['const int32_t as = (al > 0u) ? (int32_t)al : 256;',
                 'int32_t TbB = laneB / (as > 0 ? as : 256);',
                 'if (TbB > 16) { TbB = 16; }',
                 'if (nb > TbB) { nb = TbB; }',
                 'if (nb > rowBo) { nb = rowBo; }',
                 'static constexpr int pcap = (DD == 2) ? 4096 : 2048;',
                 'static constexpr int nmax = (DD == 2) ? 1024 : 1728;']:
        ck(t.count(line) == 1, 'kernel text present once: ' + line[:62], line[-40:])
    # recompute the bound over the *real* (al, pcap) domain, using the kernel's own formulas
    pre_max, post_max, w_max = 0, 0, 0
    domain = []
    for cap, nmax in ((4096, 1024), (2048, 1728)):
        for al in range(64, nmax + 1, 64):
            as_ = al                      # v2202 v2177: as = al
            pre = cap // as_              # what TbB would be before the clamp
            tb = min(16, max(1, pre))
            pre_max = max(pre_max, pre)
            post_max = max(post_max, tb)
            w_max = max(w_max, tb * as_)
            domain.append((cap, al, pre, tb, tb * as_))
    print('    domain: %d (pcap,al) points; pre-clamp max TbB=%d; post-clamp max TbB=%d; max w=%d'
          % (len(domain), pre_max, post_max, w_max))
    ck(pre_max == 64, 'pre-clamp TbB really reaches 64 (lead\'s worry quantified: as=64,pcap=4096)', str(pre_max))
    ck(post_max == 16, 'post-clamp MAX nb == 16', str(post_max))
    ck(w_max <= 4096, 'nb*as <= pcap for every domain point', str(w_max))
    m = re.search(r'int32_t pLane\[(\d+)\];', t)
    ck(bool(m) and int(m.group(1)) >= post_max, 'pLane size >= max nb',
       'pLane[%s] vs nb<=%d' % (m.group(1) if m else '?', post_max))
    ck(bool(m) and int(m.group(1)) == 16, 'pLane[16] is exactly the proven bound')
    return post_max


# ---------------------------------------------------------------- P1 algebra
def p1_algebra():
    print('\n=== P1  algebra: deleted 6-op chain == "dB += 1e30 iff ppj == qi" ===')
    import struct

    def f32(x):
        return struct.unpack('f', struct.pack('f', x))[0]
    bad = 0
    ps = [float(i) for i in range(-8, 300)] + [16383.0, 16384.0, 20479.0, 20480.0, 65535.0]
    qs = [float(i) for i in range(-8, 300)] + [16383.0, 16384.0, 20479.0, 20480.0, 65535.0]
    for p in ps:
        for q in qs:
            t = f32(f32(p - q) * f32(p - q))
            t = min(t, f32(1.0))
            t = f32(t - f32(1.0))
            t = f32(t * f32(-1.0e30))
            want = f32(1.0e30) if (p == q) else f32(0.0)
            if not (t == want or (t == 0.0 and want == 0.0)):
                bad += 1
                if bad < 4:
                    print('    mismatch p=%r q=%r old=%r want=%r' % (p, q, t, want))
    ck(bad == 0, 'chain reduces exactly to [p==q ? +1e30 : 0]',
       'exhaustive over %d x %d (p,q) pairs' % (len(ps), len(qs)))
    # f32(j) is exact for every pool j: the kernel n <= 20480 < 2**24
    ck(20480 < (1 << 24), 'float32 represents every j exactly (n <= 20480 < 2^24)')


# ---------------------------------------------------------------- extraction
def _match(text, i):
    """i = index of the opening '{'; return index just past the matching '}'."""
    d = 0
    while i < len(text):
        c = text[i]
        if c == '{':
            d += 1
        elif c == '}':
            d -= 1
            if d == 0:
                return i + 1
        i += 1
    raise RuntimeError('unbalanced brace')


def extract_block(text):
    i = text.index(ANCHOR)
    j = _match(text, i + len(ANCHOR) - 1)
    return text[i:j]


def split_new(blk):
    """whole new block -> (scalar arm only, verbatim fallback arm)."""
    el = '\n' + ' ' * 24 + '} else {'
    k = blk.index(el)
    new_arm = blk[:k]
    old_arm = blk[k + len(el):]
    old_arm = old_arm[:old_arm.rindex('}')]
    return new_arm, old_arm


# ---------------------------------------------------------------- P2 exec
SHIM = r'''
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <cmath>
#include <vector>
#include <algorithm>
#define PIPE_V 0
template <int M> static inline void PipeBarrier() {}
namespace HardEvent { enum { V_S = 0, S_V = 1, MTE3_V = 2, V_MTE3 = 3 }; }
template <int E> static inline void SetFlag(int32_t) {}
template <int E> static inline void WaitFlag(int32_t) {}
static long g_writes = 0;      // scalar SetValue count

template <typename T> struct LocalTensor {
    T *p;
    LocalTensor(T *q = 0) : p(q) {}
    LocalTensor operator[](int32_t off) const { return LocalTensor(p + off); }
    T GetValue(uint32_t i) const { return p[i]; }
    void SetValue(uint32_t i, T v) { p[i] = v; ++g_writes; }
};
static inline void Adds(LocalTensor<float> d, LocalTensor<float> s, float v, uint32_t n) {
    for (uint32_t i = 0; i < n; ++i) { d.p[i] = s.p[i] + v; }
}
static inline void Muls(LocalTensor<float> d, LocalTensor<float> s, float v, uint32_t n) {
    for (uint32_t i = 0; i < n; ++i) { d.p[i] = s.p[i] * v; }
}
static inline void Mul(LocalTensor<float> d, LocalTensor<float> a, LocalTensor<float> b, uint32_t n) {
    for (uint32_t i = 0; i < n; ++i) { d.p[i] = a.p[i] * b.p[i]; }
}
static inline void Add(LocalTensor<float> d, LocalTensor<float> a, LocalTensor<float> b, uint32_t n) {
    for (uint32_t i = 0; i < n; ++i) { d.p[i] = a.p[i] + b.p[i]; }
}
static inline void Mins(LocalTensor<float> d, LocalTensor<float> s, float v, uint32_t n) {
    for (uint32_t i = 0; i < n; ++i) { d.p[i] = (s.p[i] < v) ? s.p[i] : v; }
}
struct Dim { float r2; bool ignSame; };
struct U {
    LocalTensor<int32_t> qif;
    LocalTensor<float>   ppj;
    LocalTensor<float>   dd;
};
'''

DRIVER = r'''
static int al, as, w, nb, q, real;
static U u; static Dim a; static bool spOK;
static LocalTensor<float> dB, tB;
static std::vector<float> vdd, vtB, vppj; static std::vector<int32_t> vqif;

#include "branch_new.inc"
#include "branch_old.inc"

static void setup(int al_, int as_, int nb_, int real_, const std::vector<float> &ppj,
                  const std::vector<int32_t> &qif, float r2, const std::vector<float> &dd) {
    al = al_; as = as_; nb = nb_; w = nb_ * as_; real = real_; q = 0;
    vdd.assign(w, 0.0f); vtB.assign(w, 0.0f);
    vppj.assign(w, -1.0f); vqif.assign(nb, 0);
    for (int i = 0; i < al && i < (int)ppj.size(); ++i) { vppj[i] = ppj[i]; }
    for (int i = 0; i < nb; ++i) { vqif[i] = qif[i]; }
    for (int i = 0; i < w; ++i) { vdd[i] = dd[i]; vtB[i] = 12345.0f; }
    u.qif = LocalTensor<int32_t>(vqif.data());
    u.ppj = LocalTensor<float>(vppj.data());
    u.dd  = LocalTensor<float>(vdd.data());
    dB = LocalTensor<float>(vdd.data());
    tB = LocalTensor<float>(vtB.data());
    a.r2 = r2; a.ignSame = true; spOK = true;
}

static bool same_bits(float x, float y) {
    uint32_t a1, b1; memcpy(&a1, &x, 4); memcpy(&b1, &y, 4); return a1 == b1;
}

int main(int argc, char **argv) {
    unsigned long long s = 88172645463325252ULL;
    auto rnd = [&]() { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return s; };
    const int als[] = {64, 128, 192, 256, 320, 384, 448, 512, 576, 640, 704, 832, 960, 1024, 1728};
    const int nbs[] = {1, 2, 3, 4, 5, 8, 12, 16};
    long cases = 0, fails = 0, writes = 0;
    long cn_fb = 0, cn_real0 = 0, cn_nb16 = 0, cn_albig = 0, cn_miss = 0, cn_q0 = 0, cn_qtop = 0, cn_pool0 = 0;
    for (int ci = 0; ci < 2; ++ci) {
        const int cap = ci ? 2048 : 4096;           // DD==2 / DD==3 pcap
        const int nmax = ci ? 1728 : 1024;
        for (int ai = 0; ai < (int)(sizeof(als) / sizeof(als[0])); ++ai) {
            const int al = als[ai];
            if (al > nmax || al > cap) { continue; }
            const int as = al;                      // v2202 [v2177]: as = al
            for (int bi = 0; bi < (int)(sizeof(nbs) / sizeof(nbs[0])); ++bi) {
                const int nb = nbs[bi];
                if (nb * as > cap) { continue; }
                const int w = nb * as;
                int reals[15]; int nr = 0;
                reals[nr++] = 0;                    // outer `real > 0` guard is a *kernel* fact;
                reals[nr++] = 1;                    //   the scalar logic must still no-op safely
                reals[nr++] = 2; reals[nr++] = 3;
                reals[nr++] = (al > 8) ? 7 : al;
                reals[nr++] = (al > 64) ? 63 : al;
                reals[nr++] = (al > 64) ? 65 : al;
                reals[nr++] = al - 1; reals[nr++] = al;
                reals[nr++] = al / 2;
                reals[nr++] = (al > 460) ? 460 : al;
                reals[nr++] = (al > 504) ? 504 : al;
                reals[nr++] = 1 + (int)(rnd() % al);
                for (int ri = 0; ri < nr; ++ri) {
                    int real = reals[ri]; if (real < 0) real = 0; if (real > al) real = al;
                    for (int tsel = 0; tsel < 2; ++tsel) {   // sentinel tail class: -1 / -12345
                        const float tail = tsel ? -12345.0f : -1.0f;
                        std::vector<float> ppj(al, tail);
                        std::vector<int> pool;
                        int j = 0;
                        for (int i = 0; i < real; ++i) {
                            j += 1 + (int)(rnd() % 7);
                            pool.push_back(j);
                            ppj[i] = (float)j;      // strictly increasing real j
                        }
                        for (int qsel = 0; qsel < 7; ++qsel) {
                            std::vector<int32_t> qif(nb, 0);
                            bool has_miss = false, has_q0 = false, has_qtop = false, has_pool0 = false;
                            for (int t = 0; t < nb; ++t) {
                                int32_t vv;
                                switch ((qsel + t) % 7) {
                                    case 0: vv = real ? pool[(int)(rnd() % pool.size())] : 0; break;
                                    case 1: vv = (int32_t)(rnd() % 20481); break;
                                    case 2: vv = real ? pool[0] : 0; break;
                                    case 3: vv = real ? pool[pool.size() - 1] : 0; break;
                                    case 4: vv = 0; break;
                                    case 5: vv = (real > 0) ? (real - 1) : 0; break;
                                    default: vv = 65535; break;
                                }
                                qif[t] = vv;
                                bool hit = false;
                                for (int i = 0; i < real; ++i) { if ((int32_t)ppj[i] == vv) { hit = true; break; } }
                                if (!hit) { has_miss = true; }
                                if (vv == 0) { has_q0 = true; }
                                if (real && vv == pool[pool.size() - 1]) { has_qtop = true; }
                                if (real && vv == pool[0]) { has_pool0 = true; }
                            }
                            for (int r2sel = 0; r2sel < 8; ++r2sel) {
                                static const float r2s[8] = {0.0f, 0.01f, 0.25f, 4.0f,
                                                             1.0e28f, 1.0e29f, 1.0e30f, INFINITY};
                                const float r2 = r2s[r2sel];
                                std::vector<float> dd(w);
                                for (int i = 0; i < w; ++i) {
                                    unsigned long long r = rnd() % 100;
                                    if (r < 55)      { dd[i] = (float)(rnd() % 400) / 100.0f; }
                                    else if (r < 80) { dd[i] = 1.0e30f; }
                                    else if (r < 92) { dd[i] = INFINITY; }
                                    else             { dd[i] = 0.0f; }
                                }
                                // ---- NEW ----
                                setup(al, as, nb, real, ppj, qif, r2, dd);
                                g_writes = 0; long wn;
                                run_new();
                                wn = g_writes;
                                std::vector<float> dNew(vdd.begin(), vdd.begin() + w);
                                // ---- OLD (v2202 verbatim) ----
                                setup(al, as, nb, real, ppj, qif, r2, dd);
                                g_writes = 0;
                                run_old();
                                std::vector<float> dOld(vdd.begin(), vdd.begin() + w);
                                // ---- compare masks over every active lane ----
                                long bad = 0;
                                for (int tq = 0; tq < nb; ++tq) {
                                    for (int lane = 0; lane < al; ++lane) {
                                        int i = tq * as + lane;
                                        if ((dNew[i] <= r2) != (dOld[i] <= r2)) {
                                            if (bad < 3) printf("    mask diff tq=%d lane=%d r2=%g\n", tq, lane, r2);
                                            ++bad;
                                        }
                                    }
                                }
                                // expected scalar writes + poison positions
                                std::vector<char> poison(w, 0);
                                long want = 0;
                                for (int t = 0; t < nb; ++t) {
                                    for (int i = 0; i < real; ++i) {
                                        if ((int)ppj[i] == qif[t]) { poison[t * as + i] = 1; ++want; break; }
                                    }
                                }
                                const bool fb = !(r2 < 1.0e29f);   // mirror of the kernel gate
                                if (!fb) {
                                    if (wn != want) {
                                        if (bad < 3) printf("    write-count %ld != %ld (r2=%g)\n", wn, want, r2);
                                        ++bad;
                                    }
                                    long changed = 0;
                                    for (int i = 0; i < w; ++i) {
                                        if (poison[i]) {
                                            if (!same_bits(dNew[i], 3.0e38f)) {
                                                if (bad < 3) printf("    poison missing at %d (%g)\n", i, dNew[i]);
                                                ++bad;
                                            }
                                        } else {
                                            if (!same_bits(dNew[i], dOld[i])) {
                                                if (bad < 3) printf("    non-poison lane changed at %d\n", i);
                                                ++bad;
                                            }
                                        }
                                        if (!same_bits(dNew[i], dd[i])) { ++changed; }
                                    }
                                    if (changed != want) {
                                        if (bad < 3) printf("    changed-lane count %ld != %ld\n", changed, want);
                                        ++bad;
                                    }
                                } else {
                                    ++cn_fb;
                                    if (wn != 0) { if (bad < 3) printf("    fallback wrote %ld\n", wn); ++bad; }
                                    for (int i = 0; i < w; ++i) {
                                        if (!same_bits(dNew[i], dOld[i])) {
                                            if (bad < 3) printf("    fallback dB differs at %d\n", i);
                                            ++bad;
                                        }
                                    }
                                }
                                ++cases; writes += wn;
                                if (real == 0) { ++cn_real0; }
                                if (nb == 16) { ++cn_nb16; }
                                if (al >= 1024) { ++cn_albig; }
                                if (has_miss) { ++cn_miss; }
                                if (has_q0) { ++cn_q0; }
                                if (has_qtop) { ++cn_qtop; }
                                if (has_pool0) { ++cn_pool0; }
                                if (bad) { ++fails; }
                            }
                        }
                    }
                }
            }
        }
    }
    printf("  cases=%ld failed=%ld scalar_writes=%ld\n", cases, fails, writes);
    printf("  edge: r2>=1e29=%ld real0=%ld nb16=%ld al>=1024=%ld miss=%ld q0=%ld qtop=%ld pool0=%ld\n",
           cn_fb, cn_real0, cn_nb16, cn_albig, cn_miss, cn_q0, cn_qtop, cn_pool0);
    if (fails) { printf("RESULT: P2 FAIL\n"); return 1; }
    printf("RESULT: P2 PASS\n");
    return 0;
}
'''


def _write_branch(text, name):
    bal = text.count('{') - text.count('}')
    fname = os.path.join(OUTD, 'branch_%s.inc' % name)
    with open(fname, 'w', encoding='utf-8', newline='\n') as f:
        f.write('static void run_%s() {\n' % name)
        for ln in text.split('\n'):
            st = ln.strip()
            if st.startswith('//') or not st:
                continue
            f.write(ln + '\n')
        f.write('}' * (bal + 1) + '\n')
    return fname


def _build_and_run(src, exe):
    """-> (compile_rc, run_rc, stdout, stderr); run_rc == -1 means 'did not run'."""
    r = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, src],
                       capture_output=True, text=True, cwd=OUTD)
    if r.returncode != 0:
        return r.returncode, -1, r.stdout, r.stderr
    r = subprocess.run([exe], capture_output=True, text=True, cwd=OUTD)
    return 0, r.returncode, r.stdout, r.stderr


def p2_exec(new_body, old_body):
    print('\n=== P2  real g++ compile + execute of the extracted source text ===')
    os.makedirs(OUTD, exist_ok=True)
    _write_branch(new_body, 'new')
    _write_branch(old_body, 'old')
    src = os.path.join(OUTD, 'bench.cpp')
    with open(src, 'w', encoding='utf-8', newline='\n') as f:
        f.write(SHIM)
        f.write(DRIVER)
    rc, rrc, out, err = _build_and_run(src, os.path.join(OUTD, 'bench.exe'))
    ck(rc == 0, 'g++ compiles the extracted branch text', (err or '').strip()[:200])
    if rc != 0:
        print(err[:4000])
        return
    print(out.rstrip())
    ck(rrc == 0, 'mask bit-identical new-vs-old over the full grid')
    m = re.search(r'cases=(\d+)\s+failed=(\d+)', out)
    ck(bool(m) and int(m.group(1)) > 5000 and int(m.group(2)) == 0, 'grid size > 5000 cases',
       m.group(0) if m else '?')
    e = re.search(r'edge: r2>=1e29=(\d+) real0=(\d+) nb16=(\d+) al>=1024=(\d+) miss=(\d+) '
                  r'q0=(\d+) qtop=(\d+) pool0=(\d+)', out)
    ck(bool(e), 'edge tallies reported')
    if e:
        vals = [int(x) for x in e.groups()]
        names = ['r2>=1e29 fallback', 'real==0', 'nb==16', 'al>=1024', 'qi not in pool',
                 'qi==0', 'qi==pool[real-1]', 'qi==pool[0]']
        ck(all(v > 0 for v in vals), 'every required edge case executed',
           ', '.join('%s=%d' % (n, v) for n, v in zip(names, vals)))


# ---------------------------------------------------------------- P3 negctl
MUTANTS = [
    ('inverted compare',
     'if (pv < qf) { lo = mid + 1; } else { hi = mid - 1; }',
     'if (pv > qf) { lo = mid + 1; } else { hi = mid - 1; }'),
    ('search stops one lane short of the tail',
     'int32_t lo = 0, hi = real - 1, hit = -1;',
     'int32_t lo = 0, hi = real - 2, hit = -1;'),
    ('search skips pool[0]',
     'int32_t lo = 0, hi = real - 1, hit = -1;',
     'int32_t lo = 1, hi = real - 1, hit = -1;'),
    ('poisons lane 0 instead of the searched lane',
     'if (pLane[ts] >= 0) { dB.SetValue((uint32_t)(ts * as + pLane[ts]), 3.0e38f); }',
     'if (pLane[ts] >= 0) { dB.SetValue((uint32_t)(ts * as), 3.0e38f); }'),
    ('poison value too small to exclude',
     'dB.SetValue((uint32_t)(ts * as + pLane[ts]), 3.0e38f)',
     'dB.SetValue((uint32_t)(ts * as + pLane[ts]), 1.0e-30f)'),
    ('equivalence gate widened past 1e29',
     'if (a.r2 < 1.0e29f) {',
     'if (a.r2 < 1.0e40f) {'),
]


def p3_negctl(new_body):
    print('\n=== P3  negative control: every mutated branch must break P2 ===')
    src = os.path.join(OUTD, 'bench_mut.cpp')
    with open(src, 'w', encoding='utf-8', newline='\n') as f:
        f.write(SHIM)
        f.write(DRIVER)
    exe = os.path.join(OUTD, 'bench_mut.exe')
    for name, a, b in MUTANTS:
        if a not in new_body:
            ck(False, 'mutation site present: ' + name)
            continue
        _write_branch(new_body.replace(a, b), 'new')
        rc, rrc, out, err = _build_and_run(src, exe)
        if rc != 0:
            ck(False, 'mutant compiles: ' + name, (err or '')[:160])
            continue
        m = re.search(r'failed=(\d+)', out)
        ck(bool(m) and int(m.group(1)) > 0, 'mutant caught: ' + name,
           m.group(0) if m else out.strip()[:120])
    _write_branch(new_body, 'new')      # restore honest branch on disk


# ---------------------------------------------------------------- P4 sync
def p4_sync(t):
    print('\n=== P4  flag order + V/S visibility audit ===')
    s = t.index('if (a.r2 < 1.0e29f) {')
    e = t.index('\n' + ' ' * 24 + '} else {', s)
    blk = t[s:e]
    iv = blk.find('SetFlag<HardEvent::V_S>(0)')
    iw = blk.find('WaitFlag<HardEvent::V_S>(0)')
    fs = blk.find('dB.SetValue(')
    ls = blk.rfind('dB.SetValue(')
    sv = blk.find('SetFlag<HardEvent::S_V>(0)')
    sw = blk.find('WaitFlag<HardEvent::S_V>(0)')
    ck(0 <= iv < iw < fs, 'V_S pair precedes the first scalar UB write', '%d<%d<%d' % (iv, iw, fs))
    ck(ls < sv < sw, 'S_V pair follows the last scalar UB write', '%d<%d<%d' % (ls, sv, sw))
    ck(blk.count('SetFlag<HardEvent::V_S>(0)') == 1 and blk.count('WaitFlag<HardEvent::V_S>(0)') == 1,
       'exactly one V_S pair')
    ck(blk.count('SetFlag<HardEvent::S_V>(0)') == 1 and blk.count('WaitFlag<HardEvent::S_V>(0)') == 1,
       'exactly one S_V pair')
    ck(blk.count('dB.SetValue(') == 1, 'exactly one scalar write site', str(blk.count('dB.SetValue(')))
    ck('if (pLane[ts] >= 0)' in blk, 'idx == -1 guard present (no write when qi not in pool)')
    ck('hi = real - 1' in blk, 'search bounded by the valid prefix [0, real)')
    ck(blk.find('GetValue((uint32_t)mid)') < iv,
       'binary search issued before the V_S wait (hidden under the vector chain)')
    ck('PipeBarrier<PIPE_ALL>' not in blk, 'no new PIPE_ALL introduced')
    # the scalar arm adds ZERO vector ops / barriers
    arm = blk
    for op in ['Adds(', 'Muls(', 'Mul(', 'Mins(', 'Add(', 'PipeBarrier', 'Duplicate(']:
        ck(op not in arm, 'scalar arm adds no vector op: ' + op)
    # u.qif visibility: DMA gQJ -> PIPE_ALL, both before the block
    di = t.index('DataCopyPad(u.qif, gQJ')
    pa = t.index('PipeBarrier<PIPE_ALL>();', di)
    bi = t.index(ANCHOR)
    ck(di < pa < bi, 'u.qif: DMA then PIPE_ALL before the scalar read', '%d<%d<%d' % (di, pa, bi))
    # u.ppj visibility: RadiusSortPoolG tail carries PIPE_ALL; call precedes the block
    f0 = t.index('__aicore__ inline void RadiusSortPoolG')
    f1 = t.index('\n}\n', f0)
    fb = t[f0:f1]
    ck('Adds(u.ppj, u.tmp, 0.0f, n);' in fb and
       fb.rfind('PipeBarrier<PIPE_ALL>();') > fb.find('Adds(u.ppj, u.tmp, 0.0f, n);'),
       'u.ppj: sort writes then tail PIPE_ALL (scalar visibility)')
    ci = t.index('if (spOK && (!useHalo)) { RadiusSortPoolG<DD>')
    ck(ci < bi, 'RadiusSortPoolG call precedes the mask block', '%d<%d' % (ci, bi))


# ---------------------------------------------------------------- P5 UB
def p5_ub():
    print('\n=== P5  UB budget: no new tensor / Duplicate, layout untouched ===')
    t = open(KERNEL, encoding='utf-8').read()
    tp = open(PARKER, encoding='utf-8').read()
    tc, tpc = strip_cpp(t), strip_cpp(tp)
    ck(t.count('LocalTensor<') == tp.count('LocalTensor<'), 'no new LocalTensor declaration',
       '%d/%d' % (t.count('LocalTensor<'), tp.count('LocalTensor<')))
    ck(t.count('Duplicate(') == tp.count('Duplicate('), 'no new Duplicate',
       '%d/%d' % (t.count('Duplicate('), tp.count('Duplicate(')))
    for lit in ['188928', '181792', 'static_assert', 'oPX', 'oPZ', 'oPJ', 'oDD', 'oTM',
                'oMK', 'oRW', 'oR3', 'oHV', 'oHT', 'oSB', 'nmax', 'pcap']:
        ck(tc.count(lit) == tpc.count(lit), 'UB map / constant unchanged in code: ' + lit,
           '%d/%d' % (tc.count(lit), tpc.count(lit)))
    ck(t.count('188928') > 0, 'DD2 peak literal still present')
    ck(t.count('new ') == tp.count('new ') and t.count('new[]') == tp.count('new[]'),
       'no heap allocation introduced (AICore stack only)')


# ---------------------------------------------------------------- P6 halo
def p6_halo(t):
    print('\n=== P6  halo arm is dead => pool always sorted before the block ===')
    ck('bool haloG = false;' in t and 'haloG = true' not in t,
       'haloG is assigned false only (2D halo disabled in v2202)')
    ck('bool useHalo = haloG;' in t, 'useHalo is a pure alias of haloG')
    ck('bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && (al64 <= (int32_t)RadiusCsrUB<DD>::nmax));'
       in t, 'spOK gate present (real >= 64 on the live branch)')
    ck('if (real > 0 && al64 <= (int32_t)RadiusCsrUB<DD>::pcap) {' in t,
       'outer real>0 / al64<=pcap guard present')
    ck('int32_t nsl = 0, used = 0, real = 0, hstart = 0;' in t,
       '`real` is in scope for the inserted arm')
    # qif payload is the *query index*, encoded as a non-negative int -> qi is never -1
    ck('pQJ[(uint32_t)dst] = (float)(int32_t)(st + t);' in t and
       t.count('pQJ[') == 1 and t.count('u.qif, gQJ') >= 1,
       'qif is a non-negative query index (no qi == -1 contract hole)')


def main():
    t, tp = p0_identity()
    p0b_nb_bound(t)
    p1_algebra()
    new_body = extract_block(t)
    old_body = extract_block(tp)
    print('\n  extracted new block: %d lines; v2202 old block: %d lines'
          % (new_body.count('\n'), old_body.count('\n')))
    new_arm, fallback = split_new(new_body)
    ck('dB.SetValue' in new_arm and 'Muls(tB, tB, -1.0e30f' not in new_arm
       and 'Muls(tB, tB, -1.0e30f' in fallback
       and 'dB.SetValue' not in fallback and 'if (a.r2 < 1.0e29f)' in new_arm,
       'extraction: scalar arm = new, fallback = old chain verbatim')
    def body_only(s):
        ls = s.strip().split('\n')
        assert ls[-1].strip() == '}', 'expected a trailing closing brace'
        return '\n'.join(x.rstrip() for x in ls[:-1]).strip()
    ck(body_only(fallback) == body_only(old_body[len(ANCHOR):]),
       'fallback arm is byte-identical to the v2202 block body (only the wrapping brace differs)')
    p2_exec(new_body, old_body)
    p3_negctl(new_body)
    p4_sync(t)
    p5_ub()
    p6_halo(t)
    print('\n' + ('=' * 62))
    if FAIL:
        print('RESULT: FAIL (%d)' % len(FAIL))
        for f in FAIL:
            print('  - ' + f)
        return 1
    print('RESULT: PASS  (%s)' % PKG)
    return 0


if __name__ == '__main__':
    sys.exit(main())
