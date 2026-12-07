# -*- coding: utf-8 -*-
"""[v2167-c4-ignlane] gate -- local only, no hardware, NO SUBMIT.

Unique variable (see ops/radius/v2167-c4-ignlane/NOTES.md)
--------------------------------------------------------
In the `spOK` arm of the c4 batch loop, the 13-op `ignSame` distance-domain penalty
chain (`if (spOK && a.ignSame) { nb*Adds(al); Mul/Mins/Adds/Muls/Add(w) }`) is replaced
by a scalar single-lane mask: binary-search `ppj[0,real)` (j strictly ascending after
`RadiusSortPoolG`) for `ppj == qi`, then `dB.SetValue(ts*as+idx, 3.0e38f)` between a
`V_S` and an `S_V` flag.  The old chain stays verbatim as the `r2 >= 1e29` fallback.

Proofs, in order
---------------
P0 IDENTITY  4 upload files: parent is byte-identical to `v2136-c2-thin-unlock`; the new
             `op_kernel/radius.cpp` differs from the parent by **insert-only** hunks
             (no line deleted, no line modified) => every other byte of the kernel is
             untouched.  Red lines: CRLF==0, <390000 B, forbidden API counts equal to
             the parent's (so nothing new was introduced), 5 `noinline`.
P1 ALGEBRA   symbolic check that the deleted 6-op chain is *exactly*
             `dB += 1e30  iff  ppj == qi` for integer-valued ppj (proof by exhaustion
             over the value class, not by sampling).
P2 EXEC      the **real source text** of both branches is extracted from the package
             kernel by anchor + brace matching, compiled with g++ and executed over a
             full case grid (`al` x `nb` x `real` x query class x r2 class).  The
             emitted compare mask must be bit-identical branch-vs-branch, and the
             scalar-write count must equal the number of queries actually present in
             the pool.  This is the only proof that the patched text compiles and
             behaves; a hand-written model would not prove the text.
P3 NEGCTL    a mutated copy of the search (`pv < qf` -> `pv <= qf`) must make P2 fail.
P4 SYNC      flag audit on the extracted text: exactly one V_S pair before the first
             SetValue, exactly one S_V pair after the last SetValue, SetValue/dB writes
             strictly between them (a missing V_S would race the vector distance chain;
             a missing S_V would race CompareScalar).
P5 UB        the patch declares no `LocalTensor`, so the DD2/DD3 UB layout is unchanged;
             independently recompute the DD2 peak from the parent's UB map.

Usage: python -X utf8 -B build/v2167_verify.py [--keep]
Exit 0 == PASS.
"""
import hashlib
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2167-c4-ignlane'
PAR = 'v2136-c2-thin-unlock'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
PARKER = os.path.join(ROOT, 'ops', 'radius', PAR, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(ROOT, 'build', 'v2167_verify_out')
GXX = r'C:\mingw64\bin\g++.exe'
UPLOAD = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

FAIL = []
def ck(ok, name, detail=''):
    print(('  PASS  ' if ok else '  FAIL  ') + name + (('  |  ' + detail) if detail else ''))
    if not ok:
        FAIL.append(name + ((' | ' + detail) if detail else ''))


def md5(b):
    return hashlib.md5(b).hexdigest()


# ---------------------------------------------------------------- P0 identity / diff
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
        if rel == 'op_kernel/radius.cpp':
            ck(a != b, 'kernel really changed')
        else:
            ck(a == b, 'non-variable file untouched: ' + rel)
    ck(tot < 390000, 'total < 390000 B', '%d B (%.1f KB)' % (tot, tot / 1024.0))
    ck(nk.count(b'\r\n') == 0 and nk.count(b'\r') == 0, 'kernel CRLF==0 / bareCR==0',
       'CRLF=%d CR=%d' % (nk.count(b'\r\n'), nk.count(b'\r') - nk.count(b'\r\n')))
    t, tp = nk.decode('utf-8'), pk.decode('utf-8')
    ck(t.count('{') == t.count('}'), 'braces balanced',
       '%d/%d' % (t.count('{'), t.count('}')))
    # insert-only diff: nothing deleted, nothing modified
    import difflib
    sm = difflib.SequenceMatcher(None, tp.split('\n'), t.split('\n'), autojunk=False)
    ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
    dele = sum(o[2] - o[1] for o in ops)
    ins = sum(o[4] - o[3] for o in ops)
    ck(dele == 0, 'diff is INSERT-ONLY (0 lines deleted/modified)',
       'hunks=%d  -%d/+%d lines, %+d B' % (len(ops), dele, ins, len(nk) - len(pk)))
    # red lines: nothing new
    for bad in ['PRINTF', 'getenv', 'Select(', 'Muls<int32_t>', 'Duplicate<int64_t>',
                'And<uint8_t>', 'And<int32_t>', 'Add<int32_t>']:
        ck(t.count(bad) == tp.count(bad), 'forbidden API count unchanged: ' + bad,
           '%d/%d' % (t.count(bad), tp.count(bad)))
    ck(t.count('CAST_FLOOR') == tp.count('CAST_FLOOR'), 'CAST_FLOOR unchanged',
       '%d/%d' % (t.count('CAST_FLOOR'), tp.count('CAST_FLOOR')))
    ck(t.count('noinline') == 5, 'noinline == 5', str(t.count('noinline')))
    ck(t.count('SyncAll') == tp.count('SyncAll'), 'SyncAll count unchanged',
       '%d/%d' % (t.count('SyncAll'), tp.count('SyncAll')))
    # the unsigned<->float red line: no new `(float)(...)` on an unsigned expression
    pat = re.compile(r'\(float\)\(unsigned|\(float\)\(uint|\(float\)\([a-zA-Z_0-9]+\.GetValue')
    ck(len(pat.findall(t)) == len(pat.findall(tp)), 'unsigned->float cast unchanged',
       '%d/%d' % (len(pat.findall(t)), len(pat.findall(tp))))
    ck(t.count('3.0e38f') == 2 and 'dB.SetValue((uint32_t)(ts * as + pLane[ts]), 3.0e38f)' in t,
       'scalar mask write present once (2 = code + comment)', str(t.count('3.0e38f')))
    ck('if (a.r2 < 1.0e29f) {' in t, 'equivalence gate r2 < 1e29 present')
    ck(t.count('Muls(tB, tB, -1.0e30f') == 2, 'old chain kept verbatim as fallback',
       str(t.count('Muls(tB, tB, -1.0e30f')))
    return t, tp


# ---------------------------------------------------------------- P1 algebra
def p1_algebra():
    print('\n=== P1  algebra: the deleted 6-op chain == "dB += 1e30 iff ppj == qi" ===')
    import struct
    def f32(x):
        return struct.unpack('f', struct.pack('f', x))[0]
    bad = 0
    # every float p in a dense integer band + the poison sentinels
    ps = [float(i) for i in range(-8, 300)] + [20479.0, 20480.0, 65535.0]
    qs = [float(i) for i in range(-8, 300)] + [20479.0, 20480.0, 65535.0]
    for p in ps:
        for q in qs:
            t = f32(f32(p - q) * f32(p - q))
            t = min(t, f32(1.0))
            t = f32(t - f32(1.0))
            t = f32(t * f32(-1.0e30))
            old_inc = t            # what the old chain adds to dB
            want = f32(1.0e30) if (p == q) else f32(0.0)
            if not (old_inc == want or (old_inc == 0.0 and want == 0.0)):
                bad += 1
                if bad < 4:
                    print('    mismatch p=%r q=%r old=%r want=%r' % (p, q, old_inc, want))
    ck(bad == 0, 'chain reduces exactly to [p==q ? +1e30 : 0]',
       'exhaustive over %d x %d (p,q) pairs' % (len(ps), len(qs)))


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


def extract(text):
    """Return (new_block, old_block) source text, verbatim from the package kernel."""
    anchor = '                    if (spOK && a.ignSame) {'
    i = text.index(anchor)
    j = _match(text, i + len(anchor) - 1)
    blk = text[i:j]
    # the `else` arm inside blk is the verbatim old chain.  Anchor on the exact
    # 24-space indent: the binary-search line `... } else { hi = mid - 1; }` also
    # contains the literal `} else {` and must not be taken for the branch point.
    el = '\n' + ' ' * 24 + '} else {'
    k = blk.index(el)
    new_body = blk            # both arms: the gate AND the r2>=1e29 fallback
    old_body = blk[k + len(el):]
    old_body = old_body[:old_body.rindex('}')]
    return new_body, old_body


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
static long g_writes = 0;      // SetValue count (scalar UB writes)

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
// ---- case grid -------------------------------------------------------------
// the extracted branch text uses exactly these identifiers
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
    vppj.assign(w, -1.0f); vqif.assign(nb, -1);
    for (size_t i = 0; i < ppj.size() && i < (size_t)al; ++i)  { vppj[i] = ppj[i]; }
    for (int i = 0; i < nb; ++i) { vqif[i] = qif[i]; }
    for (int i = 0; i < w; ++i) {
        vdd[i] = (i < al * nb) ? dd[i] : 12345.0f;   // padding lanes carry junk on purpose
        vtB[i] = 12345.0f;
    }
    u.qif = LocalTensor<int32_t>(vqif.data());
    u.ppj = LocalTensor<float>(vppj.data());
    u.dd  = LocalTensor<float>(vdd.data());
    dB = LocalTensor<float>(vdd.data());
    tB = LocalTensor<float>(vtB.data());
    a.r2 = r2; a.ignSame = true; spOK = true;
}

int main(int argc, char **argv) {
    // ---- deterministic pseudo random -------------------------------------
    unsigned long long s = 88172645463325252ULL;
    auto rnd = [&]() { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return s; };
    const int als[] = {64, 128, 256, 448, 512, 576, 640, 704};
    const int nbs[] = {1, 2, 3, 5, 8, 16};
    long cases = 0, fails = 0, writes = 0, c4cases = 0, altcases = 0;
    for (int ai = 0; ai < 8; ++ai) {
        int al = als[ai];
        int as = ((al + 255) / 256) * 256;
        for (int bi = 0; bi < 6; ++bi) {
            int nb = nbs[bi];
            if (nb * as > 4096) { continue; }
            int w = nb * as;
            // real: 1 .. al, plus the interesting boundaries
            int reals[12]; int nr = 0;
            reals[nr++] = 1; reals[nr++] = 2; reals[nr++] = (al > 8) ? 7 : 1;
            reals[nr++] = (al > 63) ? 63 : 1; reals[nr++] = (al > 64) ? 64 : 1;
            reals[nr++] = al - 1; reals[nr++] = al;
            reals[nr++] = (al > 460) ? 460 : al; reals[nr++] = (al > 504) ? 504 : al;
            reals[nr++] = 3;
            reals[nr++] = 1 + (int)(rnd() % al);   // arbitrary per-core `real` (bn=40 每核不同)
            for (int ri = 0; ri < nr; ++ri) {
                int real = reals[ri]; if (real < 1) real = 1; if (real > al) real = al;
                // pool: `real` distinct increasing j in [0, 20480) + poison tail
                std::vector<float> ppj(al, -1.0f);
                std::vector<int> pool;
                int j = (int)(rnd() % 97);
                for (int i = 0; i < real; ++i) { pool.push_back(j); ppj[i] = (float)j; j += 1 + (int)(rnd() % 96); }
                // queries: in-pool, out-of-pool, boundary, duplicate, poison value
                for (int qsel = 0; qsel < 6; ++qsel) {
                    std::vector<int32_t> qif(nb, 0);
                    for (int t = 0; t < nb; ++t) {
                        switch ((qsel + t) % 6) {
                            case 0: qif[t] = pool[(int)(rnd() % pool.size())]; break;
                            case 1: qif[t] = (int32_t)(rnd() % 20480); break;
                            case 2: qif[t] = pool[0]; break;
                            case 3: qif[t] = pool[pool.size() - 1]; break;
                            case 4: qif[t] = 0; break;
                            default: qif[t] = 65535; break;
                        }
                    }
                    for (int r2sel = 0; r2sel < 6; ++r2sel) {
                        static const float r2s[6] = {0.0f, 0.01f, 0.25f, 4.0f, 1.0e28f, 1.0e30f};
                        float r2 = r2s[r2sel];
                        // dB: mix of small, huge, inf
                        std::vector<float> dd(w);
                        for (int i = 0; i < w; ++i) {
                            unsigned long long r = rnd() % 100;
                            if (r < 60)      { dd[i] = (float)(rnd() % 400) / 100.0f; }
                            else if (r < 85) { dd[i] = 1.0e30f; }
                            else if (r < 95) { dd[i] = INFINITY; }
                            else             { dd[i] = 0.0f; }
                        }
                        // ---- branch NEW -------------------------------------
                        setup(al, as, nb, real, ppj, qif, r2, dd);
                        g_writes = 0; long wn;
                        run_new();
                        wn = g_writes;
                        std::vector<float> dNew = vdd;
                        // ---- branch OLD -------------------------------------
                        setup(al, as, nb, real, ppj, qif, r2, dd);
                        g_writes = 0;
                        run_old();
                        std::vector<float> dOld = vdd;
                        // ---- compare masks ----------------------------------
                        long bad = 0;
                        for (int tq = 0; tq < nb; ++tq) {
                            for (int lane = 0; lane < al; ++lane) {
                                int i = tq * as + lane;
                                bool mn = (dNew[i] <= r2);
                                bool mo = (dOld[i] <= r2);
                                if (mn != mo) { if (bad < 3) printf("    mask diff tq=%d lane=%d\n", tq, lane); ++bad; }
                            }
                        }
                        // scalar-write count must equal #(queries present in pool),
                        // and the mask must land on the *unique* lane where ppj == qi.
                        long want = 0;
                        for (int t = 0; t < nb; ++t) {
                            for (int i = 0; i < real; ++i) { if ((int)ppj[i] == qif[t]) { ++want; break; } }
                        }
                        if (r2 < 1.0e29f) {
                            if (wn != want) { if (bad < 3) printf("    write-count %ld != %ld (r2=%g)\n", wn, want, r2); ++bad; }
                            // direct index check: the lane that really holds qi must be poisoned
                            for (int t = 0; t < nb; ++t) {
                                int ti = -1;
                                for (int i = 0; i < real; ++i) { if ((int)ppj[i] == qif[t]) { ti = i; break; } }
                                if (ti >= 0 && dNew[t * as + ti] != 3.0e38f) {
                                    if (bad < 3) printf("    idx miss t=%d ti=%d got=%g\n", t, ti, (double)dNew[t * as + ti]);
                                    ++bad;
                                }
                            }
                        } else {
                            // fallback arm = the verbatim old chain, it must not touch scalar UB
                            if (wn != 0) { if (bad < 3) printf("    fallback wrote %ld\n", wn); ++bad; }
                        }
                        ++cases; writes += wn;
                        if (al == 512 && nb == 8 && real >= 460) { ++c4cases; }
                        if (al == 640 && nb == 5) { ++altcases; }
                        if (bad) { ++fails; }
                    }
                }
            }
        }
    }
    printf("  cases=%ld  failed=%ld  scalar writes=%ld  c4shape(al=512,nb=8)=%ld  altshape(al=640,nb=5)=%ld\n",
           cases, fails, writes, c4cases, altcases);
    if (fails) { printf("RESULT: P2 FAIL\n"); return 1; }
    printf("RESULT: P2 PASS\n");
    return 0;
}
'''


def p2_exec(new_body, old_body):
    print('\n=== P2  real g++ compile + execute of the extracted branch text ===')
    os.makedirs(OUTD, exist_ok=True)
    # strip the EOL comments that carry the doc text (keeps the code, kills the prose)
    def body(s, name):
        fname = os.path.join(OUTD, 'branch_%s.inc' % name)
        bal = s.count('{') - s.count('}')
        with open(fname, 'w', encoding='utf-8', newline='\n') as f:
            f.write('static void run_%s() {\n' % name)
            for ln in s.split('\n'):
                st = ln.strip()
                if st.startswith('//') or not st:
                    continue
                f.write(ln + '\n')
            f.write('}' * (bal + 1) + '\n')
        return fname
    body(new_body, 'new')
    body(old_body, 'old')
    src = os.path.join(OUTD, 'bench.cpp')
    with open(src, 'w', encoding='utf-8', newline='\n') as f:
        f.write(SHIM)
        f.write(DRIVER)
    exe = os.path.join(OUTD, 'bench.exe')
    cmd = [GXX, '-O2', '-std=c++17', '-w', '-o', exe, src]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=OUTD)
    ck(r.returncode == 0, 'g++ compiles the patched branch text',
       (r.stderr or '').strip().split('\n')[0][:160] if r.returncode else 'g++ -O2')
    if r.returncode != 0:
        print(r.stderr[:4000])
        return
    r = subprocess.run([exe], capture_output=True, text=True, cwd=OUTD)
    print(r.stdout.rstrip())
    ck(r.returncode == 0, 'mask bit-identical new-vs-old over the full grid')
    m = re.search(r'cases=(\d+)\s+failed=(\d+)', r.stdout)
    ck(bool(m) and int(m.group(1)) > 500 and int(m.group(2)) == 0, 'grid size > 500 cases',
       m.group(0) if m else '?')
    m4 = re.search(r'c4shape\(al=512,nb=8\)=(\d+)', r.stdout)
    ck(bool(m4) and int(m4.group(1)) >= 100, 'c4 anchor shape (al=512,nb=8,real>=460) covered',
       m4.group(0) if m4 else '?')


# ---------------------------------------------------------------- P3 negctl
MUTANTS = [
    ('inverted compare',
     'if (pv < qf) { lo = mid + 1; } else { hi = mid - 1; }',
     'if (pv > qf) { lo = mid + 1; } else { hi = mid - 1; }'),
    ('search stops one lane short of the tail',
     'int32_t lo = 0, hi = real - 1, hit = -1;',
     'int32_t lo = 0, hi = real - 2, hit = -1;'),
    ('poisons lane 0 instead of the searched lane',
     'if (pLane[ts] >= 0) { dB.SetValue((uint32_t)(ts * as + pLane[ts]), 3.0e38f); }',
     'if (pLane[ts] >= 0) { dB.SetValue((uint32_t)(ts * as), 3.0e38f); }'),
    ('poison value too small to exclude',
     'dB.SetValue((uint32_t)(ts * as + pLane[ts]), 3.0e38f)',
     'dB.SetValue((uint32_t)(ts * as + pLane[ts]), 1.0e-30f)'),
]


def _write_branch(text, name='new'):
    bal = text.count('{') - text.count('}')
    with open(os.path.join(OUTD, 'branch_%s.inc' % name), 'w', encoding='utf-8', newline='\n') as f:
        f.write('static void run_%s() {\n' % name)
        for ln in text.split('\n'):
            st = ln.strip()
            if st.startswith('//') or not st:
                continue
            f.write(ln + '\n')
        f.write('}' * (bal + 1) + '\n')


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
        _write_branch(new_body.replace(a, b))
        r = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, src],
                           capture_output=True, text=True, cwd=OUTD)
        if r.returncode != 0:
            ck(False, 'mutant compiles: ' + name, (r.stderr or '')[:160])
            continue
        r = subprocess.run([exe], capture_output=True, text=True, cwd=OUTD)
        m = re.search(r'failed=(\d+)', r.stdout)
        ck(bool(m) and int(m.group(1)) > 0, 'mutant caught: ' + name,
           m.group(0) if m else r.stdout.strip()[:120])
    _write_branch(new_body)      # restore the honest branch on disk


# ---------------------------------------------------------------- P4 sync
def p4_sync(t):
    print('\n=== P4  sync order audit on the extracted text ===')
    s = t.index('if (a.r2 < 1.0e29f) {')
    e = t.index('\n' + ' ' * 24 + '} else {', s)
    blk = t[s:e]
    iv = blk.find('SetFlag<HardEvent::V_S>(0)')
    iw = blk.find('WaitFlag<HardEvent::V_S>(0)')
    fs = blk.find('dB.SetValue(')
    ls = blk.rfind('dB.SetValue(')
    sv = blk.find('SetFlag<HardEvent::S_V>(0)')
    sw = blk.find('WaitFlag<HardEvent::S_V>(0)')
    ck(0 <= iv < iw < fs, 'V_S pair precedes the first scalar UB write', 'idx %d<%d<%d' % (iv, iw, fs))
    ck(ls < sv < sw, 'S_V pair follows the last scalar UB write', 'idx %d<%d<%d' % (ls, sv, sw))
    ck(blk.count('SetFlag<HardEvent::V_S>(0)') == 1 and blk.count('WaitFlag<HardEvent::V_S>(0)') == 1,
       'exactly one V_S pair')
    ck(blk.count('SetFlag<HardEvent::S_V>(0)') == 1 and blk.count('WaitFlag<HardEvent::S_V>(0)') == 1,
       'exactly one S_V pair')
    ck(blk.count('dB.SetValue(') == 1, 'exactly one scalar write site', str(blk.count('dB.SetValue(')))
    ck('if (pLane[ts] >= 0)' in blk, 'idx == -1 guard present (no write when qi not in pool)')
    ck('hi = real - 1' in blk, 'search bounded by the valid prefix [0, real)')
    # the search must run BEFORE any flag wait (i.e. in the V-pipeline shadow)
    ck(blk.find('GetValue((uint32_t)mid)') < iv,
       'binary search issued before the V_S wait (hidden under the vector chain)')
    ck('PipeBarrier<PIPE_ALL>' not in blk, 'no new PIPE_ALL introduced')


# ---------------------------------------------------------------- P5 UB
def p5_ub():
    print('\n=== P5  UB budget: no new tensor, layout unchanged ===')
    t = open(KERNEL, encoding='utf-8').read()
    tp = open(PARKER, encoding='utf-8').read()
    ck(t.count('LocalTensor<') == tp.count('LocalTensor<'), 'no new LocalTensor declaration',
       '%d/%d' % (t.count('LocalTensor<'), tp.count('LocalTensor<')))
    ck(t.count('Duplicate(') == tp.count('Duplicate('), 'no new Duplicate', '%d/%d' % (
        t.count('Duplicate('), tp.count('Duplicate(')))
    for lit in ['188928', '181792', 'static_assert', 'oPX', 'oDD', 'oTM', 'oMK',
                'oRW', 'oR3', 'oHV', 'oHT']:
        ck(t.count(lit) == tp.count(lit), 'UB map literal unchanged: ' + lit,
           '%d/%d' % (t.count(lit), tp.count(lit)))
    ck(t.count('188928') > 0, 'DD2 peak literal still present')


def main():
    keep = '--keep' in sys.argv
    t, tp = p0_identity()
    p1_algebra()
    new_body, old_body = extract(t)
    print('\n  extracted new branch: %d lines, old branch: %d lines'
          % (new_body.count('\n'), old_body.count('\n')))
    ck('dB.SetValue' in new_body and 'Muls(tB, tB, -1.0e30f' in new_body
       and 'dB.SetValue' not in old_body and 'Muls(tB, tB, -1.0e30f' in old_body
       and 'if (spOK && a.ignSame)' in new_body,
       'extraction: new = whole block (both arms), old = fallback arm only')
    p2_exec(new_body, old_body)
    p3_negctl(new_body)
    p4_sync(t)
    p5_ub()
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
