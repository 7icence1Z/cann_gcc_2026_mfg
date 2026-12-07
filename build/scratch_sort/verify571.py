#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v571-scratch-sort 的离线语义验证（只证语义，不证性能）。

做法：
  ① 从 ops/radius/v571-scratch-sort/op_kernel/radius.cpp 抽出 [CORE-BEGIN]..[CORE-END] 段；
  ② 用 build/research/2dtile/shim2dt.h（真语义伪向量 API）拼一个 TU，套一个极简 driver；
  ③ 用 numpy 按「已定案语义」逐槽算 golden，与 kernel 输出逐元素对拍。

注意：**这不是题面 golden 的复原**，只证明本包实现了我写在 NOTES.md §2 的那套语义。
"""
import io
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v571-scratch-sort', 'op_kernel', 'radius.cpp')
GXX = r'C:\mingw64\bin\g++.exe'
BUILD = os.path.join(HERE, 'build')

DRIVER = r'''
// ------------------------------- driver -------------------------------
using namespace ss571;
struct Case571 {
    int n, d, m, k, bx, by, ign;
    float r, r2;
    std::vector<float> x, y;
    std::vector<long long> px, py;
};

static bool ReadCase571(const char *path, Case571 &c)
{
    FILE *f = fopen(path, "rb");
    if (!f) { return false; }
    int hdr[8] = {0};
    float rr[2] = {0.0f, 0.0f};
    if (fscanf(f, "%d %d %d %d %d %d %d %f %f", &hdr[0], &hdr[1], &hdr[2], &hdr[3], &hdr[4],
                &hdr[5], &hdr[6], &rr[0], &rr[1]) != 9) { fclose(f); return false; }
    c.n = hdr[0]; c.d = hdr[1]; c.m = hdr[2]; c.k = hdr[3];
    c.bx = hdr[4]; c.by = hdr[5]; c.ign = hdr[6];
    c.r = rr[0]; c.r2 = rr[1];
    c.x.resize((size_t)c.n * c.d);
    c.y.resize((size_t)c.m * c.d);
    c.px.resize((size_t)c.bx + 1);
    c.py.resize((size_t)c.by + 1);
    for (size_t i = 0; i < c.x.size(); ++i) { if (fscanf(f, "%f", &c.x[i]) != 1) { fclose(f); return false; } }
    for (size_t i = 0; i < c.y.size(); ++i) { if (fscanf(f, "%f", &c.y[i]) != 1) { fclose(f); return false; } }
    for (size_t i = 0; i < c.px.size(); ++i) { if (fscanf(f, "%lld", &c.px[i]) != 1) { fclose(f); return false; } }
    for (size_t i = 0; i < c.py.size(); ++i) { if (fscanf(f, "%lld", &c.py[i]) != 1) { fclose(f); return false; } }
    fclose(f);
    return true;
}

static unsigned short F2H571(float f)
{
    unsigned int u;
    memcpy(&u, &f, 4);
    const unsigned int s = (u >> 16) & 0x8000u;
    int e = (int)((u >> 23) & 0xFFu) - 127 + 15;
    unsigned int mant = u & 0x7FFFFFu;
    if (((u >> 23) & 0xFFu) == 0xFFu) { return (unsigned short)(s | 0x7C00u | (mant ? 0x200u : 0u)); }
    if (f == 0.0f) { return (unsigned short)s; }
    if (e <= 0) { return (unsigned short)s; }
    if (e >= 31) { return (unsigned short)(s | 0x7C00u); }
    unsigned int h = s | ((unsigned int)e << 10) | (mant >> 13);
    return (unsigned short)h;
}

int main(int argc, char **argv)
{
    if (argc < 4) { fprintf(stderr, "usage: exe <case> <bn> <out>\n"); return 2; }
    Case571 c;
    if (!ReadCase571(argv[1], c)) { fprintf(stderr, "bad case\n"); return 3; }
    const int bn = atoi(argv[2]);
    const size_t E = (size_t)c.m * c.k;
    std::vector<long long> o0(E, 0), o1(E, 0);
    // fp16 载体：坐标全在 1/4 网格上，可精确表示
    std::vector<unsigned short> xh(c.x.size()), yh(c.y.size());
    for (size_t i = 0; i < c.x.size(); ++i) { xh[i] = F2H571(c.x[i]); }
    for (size_t i = 0; i < c.y.size(); ++i) { yh[i] = F2H571(c.y[i]); }
    const int isFp16 = (argc >= 5 && atoi(argv[4]) != 0) ? 1 : 0;

    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(isFp16 ? (void *)xh.data() : (void *)c.x.data());
    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(isFp16 ? (void *)yh.data() : (void *)c.y.data());
    __gm__ int64_t *px = reinterpret_cast<__gm__ int64_t *>(c.px.data());
    __gm__ int64_t *py = reinterpret_cast<__gm__ int64_t *>(c.py.data());
    __gm__ int64_t *op0 = reinterpret_cast<__gm__ int64_t *>(o0.data());
    __gm__ int64_t *op1 = reinterpret_cast<__gm__ int64_t *>(o1.data());

    for (int bid = 0; bid < bn; ++bid) {
        RadiusCoreArgs a;
        memset(&a, 0, sizeof(a));
        a.m = (uint32_t)c.m;
        a.k = (uint32_t)c.k;
        a.bx = (uint32_t)c.bx;
        a.by = (uint32_t)c.by;
        a.n = (uint32_t)c.n;
        a.q0 = (uint32_t)((long long)c.m * bid / bn);
        a.q1 = (uint32_t)((long long)c.m * (bid + 1) / bn);
        a.r = c.r;
        a.r2 = c.r2;
        a.ignSame = (uint32_t)c.ign;
        a.seg = (c.bx > 1 || c.by > 1) ? 1u : 0u;
        a.probe = 0u;
        a.bhead = 0u;
        a.qblk = 0u;
        a.gcap = (uint32_t)(argc >= 6 ? atoi(argv[5]) : 0);
        a.chunk = (uint32_t)(argc >= 7 ? atoi(argv[6]) : 64);
        a.x = xp;
        a.y = yp;
        a.px = px;
        a.py = py;
        a.o0 = op0;
        a.o1 = op1;
        if (a.q0 >= a.q1) { continue; }
        if (isFp16) {
            if (c.d == 3) { RadiusRunRange<3, true>(a); } else { RadiusRunRange<2, true>(a); }
        } else {
            if (c.d == 3) { RadiusRunRange<3, false>(a); } else { RadiusRunRange<2, false>(a); }
        }
    }

    FILE *f = fopen(argv[3], "wb");
    if (!f) { return 4; }
    for (size_t i = 0; i < E; ++i) { fprintf(f, "%lld %lld\n", o0[i], o1[i]); }
    fclose(f);
    return 0;
}
'''


def extract_core():
    with io.open(KERNEL, 'r', encoding='utf-8') as f:
        src = f.read()
    a = src.index('[CORE-BEGIN]')
    b = src.index('[CORE-END]')
    core = src[a:b]
    return core[core.index('\n') + 1:]


def compose():
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    head = (
        '#include <cstdio>\n#include <cstdlib>\n#include <cstring>\n#include <cstdint>\n'
        '#include <cmath>\n#include <vector>\n#include <string>\n'
        '#define FPGATE_FLUSH 0\n'
        '#define __gm__\n#define __aicore__\n'
    )
    tu = head + shim + '\nusing namespace AscendC;\n' + extract_core() + DRIVER
    os.makedirs(BUILD, exist_ok=True)
    p = os.path.join(BUILD, 'tu571.cpp')
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(tu)
    return p


def build(exe):
    p = compose()
    cmd = [GXX, '-O2', '-std=c++17', '-w', '-o', exe, p]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-4000:])
        print(r.stderr[-8000:])
        sys.exit('COMPILE FAIL rc=%d' % r.returncode)
    print('compile OK ->', exe)


# ------------------------------ oracle ------------------------------
def oracle(c):
    n, d, m, k, bx, by = c['n'], c['d'], c['m'], c['k'], c['bx'], c['by']
    x = np.asarray(c['x'], dtype=np.float32).reshape(n, d)
    y = np.asarray(c['y'], dtype=np.float32).reshape(m, d)
    px = np.asarray(c['px'], dtype=np.int64)
    py = np.asarray(c['py'], dtype=np.int64)
    r2 = np.float32(c['r2'])
    ign = c['ign']
    e0 = np.full((m, k), -1, dtype=np.int64)
    e1 = np.full((m, k), -1, dtype=np.int64)
    for i in range(m):
        b = 0
        for t in range(by):
            if py[t] <= i:
                b = t
        bc = min(b, bx - 1)
        xb, xbe = int(px[bc]), int(px[bc + 1])
        if xbe > n:
            xbe = n
        if xb > xbe:
            xb = xbe
        span = list(range(xb, xbe)) + list(range(xbe, n)) + list(range(0, xb))
        out = []
        for j in span:
            if ign and j == i:
                continue
            dx = np.float32(x[j, 0] - y[i, 0])
            d2 = np.float32(dx * dx)
            for dd in range(1, d):
                dy = np.float32(x[j, dd] - y[i, dd])
                d2 = np.float32(d2 + np.float32(dy * dy))
            if d2 <= r2:
                out.append(j)
        out = out[:k]
        for t, j in enumerate(out):
            e0[i, t] = i
            e1[i, t] = j
    return e0, e1


def gen_cases(seed=571):
    rng = np.random.RandomState(seed)
    cases = []

    def mk(name, n, d, m, k, r, bx, by, ign, fp16, density=0.3, nx=None):
        px = [0]
        if bx > 1:
            cuts = sorted(rng.choice(range(1, n), bx, replace=False).tolist())
            px = [0] + cuts + [n]
        else:
            px = [0, n]
        py = [0]
        if by > 1:
            cuts = sorted(rng.choice(range(1, m), by, replace=False).tolist())
            py = [0] + cuts + [m]
        else:
            py = [0, m]
        x = (rng.randint(-8, 9, size=(n, d)) / 4.0).astype(np.float32)
        y = (rng.randint(-8, 9, size=(m, d)) / 4.0).astype(np.float32)
        if fp16:
            x = x.astype(np.float16).astype(np.float32)
            y = y.astype(np.float16).astype(np.float32)
        return dict(name=name, n=n, d=d, m=m, k=k, r=float(r), r2=float(np.float32(r) * np.float32(r)),
                    bx=bx, by=by, ign=ign, fp16=int(fp16),
                    x=x.reshape(-1).tolist(), y=y.reshape(-1).tolist(), px=px, py=py)

    cases.append(mk('c1_single_d2_fp32', 70, 2, 9, 4, 1.5, 1, 1, 0, 0))
    cases.append(mk('c2_single_d3_fp16_ign', 133, 3, 13, 8, 2.0, 1, 1, 1, 1))
    cases.append(mk('c3_multi_x_d2', 97, 2, 12, 6, 1.5, 3, 1, 0, 0))
    cases.append(mk('c4_multi_y_d3_fp16', 65, 3, 10, 5, 1.5, 1, 2, 1, 1))
    cases.append(mk('c5_bxneby_d2', 50, 2, 15, 4, 2.0, 2, 3, 0, 0))
    cases.append(mk('c6_r0', 40, 2, 7, 3, 0.0, 1, 1, 0, 0))
    cases.append(mk('c7_short_n', 37, 3, 6, 8, 1.0, 1, 1, 1, 0))
    cases.append(mk('c8_dense_k', 90, 2, 8, 4, 9.0, 1, 1, 0, 1))
    cases.append(mk('c9_k_gt_hits', 60, 3, 5, 16, 0.75, 1, 1, 0, 0))
    cases.append(mk('c10_big_n_d3', 200, 3, 20, 8, 2.0, 1, 1, 1, 0))
    cases.append(mk('c11_many_q_k64', 300, 3, 45, 64, 2.0, 1, 1, 0, 1))
    return cases


def main():
    os.makedirs(BUILD, exist_ok=True)
    exe = os.path.join(BUILD, 'tu571.exe')
    build(exe)
    cases = gen_cases()
    nfail = 0
    total_slots = 0
    for c in cases:
        cp = os.path.join(BUILD, 'case_%s.txt' % c['name'])
        with io.open(cp, 'w', encoding='utf-8', newline='\n') as f:
            f.write('%d %d %d %d %d %d %d %.9g %.9g\n' % (c['n'], c['d'], c['m'], c['k'], c['bx'],
                                                          c['by'], c['ign'], c['r'], c['r2']))
            f.write(' '.join('%.9g' % v for v in c['x']) + '\n')
            f.write(' '.join('%.9g' % v for v in c['y']) + '\n')
            f.write(' '.join('%d' % v for v in c['px']) + '\n')
            f.write(' '.join('%d' % v for v in c['py']) + '\n')
        e0, e1 = oracle(c)
        for bn, chunk, gcap in ((1, 64, 0), (3, 64, 0), (1, 128, 0), (2, 64, 4),
                                (40, 64, 8), (1, 192, 16)):
            outp = os.path.join(BUILD, 'out_%s_%d_%d_%d.txt' % (c['name'], bn, chunk, gcap))
            r = subprocess.run([exe, cp, str(bn), outp, str(c['fp16']), str(gcap), str(chunk)],
                               capture_output=True, text=True)
            if r.returncode != 0:
                print('[FAIL-RUN] %s bn=%d rc=%d %s' % (c['name'], bn, r.returncode, r.stderr[-500:]))
                nfail += 1
                continue
            got = np.loadtxt(outp, dtype=np.int64).reshape(-1, 2)
            ok = True
            for t in range(c['m'] * c['k']):
                if got[t, 0] != e0.reshape(-1)[t] or got[t, 1] != e1.reshape(-1)[t]:
                    ok = False
                    print('[MISMATCH] %s bn=%d chunk=%d g=%d slot=%d got=(%d,%d) want=(%d,%d)'
                          % (c['name'], bn, chunk, gcap, t, got[t, 0], got[t, 1],
                             e0.reshape(-1)[t], e1.reshape(-1)[t]))
                    break
            total_slots += c['m'] * c['k']
            if not ok:
                nfail += 1
            else:
                print('[ok] %-22s bn=%d chunk=%3d g=%2d  slots=%d' % (c['name'], bn, chunk, gcap, c['m'] * c['k']))
    print('\n%s  cases=%d  slotchecks=%d  fails=%d' % ('PASS' if nfail == 0 else 'FAIL', len(cases), total_slots, nfail))
    return 0 if nfail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
