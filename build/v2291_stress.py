# -*- coding: utf-8 -*-
"""v2291-c5-flatq3 专项压测：大 shape 0 diff + 精确边界用例 + 回退计数器。

用法:  python -B build/v2291_stress.py

做三件事（只用本包 + build/ 里的既有仪器，不改任何冻结文件）：
  1) 用 v2202_suite 同一套 TU 拼装方式编一个带插桩的可执行文件（插桩只进 TU，不进 radius.cpp）：
       [FQ3ARM ] bid nRes fall      —— 每核驻留容量与是否回退
       [FQ3FALL] bid nRes got       —— 触发"驻留溢出 ⇒ 流式回退"的那一次（本文件要求大 shape 为 0 次）
       [FQ3Q   ] bid qb ln nq       —— 每批查询的命中查询数（用于 Σnq == m 校验）
  2) 大 shape（n=61440, m=5120, D=3, k=64, fp16, bn=40）与 golden 逐字节对拍 ⇒ 0 diff、回退 0 次
  3) 6 组精确边界用例（d2==0 / d2==r² / d2 略大 / 查询落在 slab 边界 / 查询在全局 x 极值 / n、m 尾块 /
     满 K 截断）+ 1 组强制回退用例（驻留必然溢出）⇒ 全部 0 diff
"""
import io
import os
import sys
import time
import zlib
import subprocess

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))

import ab2dt as ab          # noqa: E402
import run_suite as rs      # noqa: E402

PKG = 'v2291-c5-flatq3'
COREP = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, 'v2291_stress')
DN = 3      # 本包闸门只吃 DD==3
KN = 64     # 本包闸门只吃 k==64
BN = 40     # 判题拓扑

INS = [
    # 每核驻留结束：nRes / fall
    ('    GlobalTensor<int64_t> g0, g1;',
     '    fprintf(stderr, "[FQ3ARM] bid=%d nRes=%d fall=%d\\n", (int)bid, (int)nRes, (int)fall);\n'
     '    GlobalTensor<int64_t> g0, g1;'),
    # 溢出 ⇒ 回退（必须一次都不出）—— v2291 修 32 B 对齐后，跳过判据的量从 got 变成 gt
    ('        if (nRes + gt > RES) { fall = 1; break; }',
     '        if (nRes + gt > RES) {\n'
     '            fprintf(stderr, "[FQ3FALL] bid=%d nRes=%d gt=%d\\n", (int)bid, (int)nRes, (int)gt);\n'
     '            fall = 1; break; }'),
    # 每批命中查询数
    ('        const int32_t nq = (int32_t)cq;',
     '        const int32_t nq = (int32_t)cq;\n'
     '        fprintf(stderr, "[FQ3Q] bid=%d qb=%d ln=%d nq=%d\\n", (int)bid, (int)qb, (int)ln, (int)nq);'),
    # 行内追加的两条分支：向量分支只在 cnt 8 对齐时走（32 B 写粒度断言）
    ('            const int32_t np = (nd + 7) & ~7;',
     '            const int32_t np = (nd + 7) & ~7;\n'
     '            fprintf(stderr, "[FQ3VEC] cnt=%d np=%d\\n", (int)cnt, (int)np);'),
    ('            for (int32_t s = 0; s < nd; ++s) { rw.SetValue((uint32_t)(cnt + s), jw.GetValue((uint32_t)s)); }',
     '            fprintf(stderr, "[FQ3SCA] cnt=%d nd=%d\\n", (int)cnt, (int)nd);\n'
     '            for (int32_t s = 0; s < nd; ++s) { rw.SetValue((uint32_t)(cnt + s), jw.GetValue((uint32_t)s)); }'),
]


def build(pkg=PKG):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX anchor: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(COREP)
    for old, new in rs.INJ:
        assert core.count(old) == 1, 'INJ anchor %d: %s' % (core.count(old), old[:60])
        core = core.replace(old, new)
    for old, new in INS:
        assert core.count(old) == 1, 'stress anchor hit %d: %s' % (core.count(old), old[:60])
        core = core.replace(old, new)
    parts = [
        '// build/v2291_stress.py  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        rs.DECL,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        rs.SHIMBASE, rs.SHIMTXT,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core,
        rs.RUNTIME,
        drv + rs.DUMP,
    ]
    os.makedirs(OUTD, exist_ok=True)
    tu = os.path.join(OUTD, '_tu_%s.cpp' % pkg)
    exe = os.path.join(OUTD, '_%s.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    t0 = time.monotonic()
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or '')[-6000:])
        raise SystemExit('compile FAIL')
    return exe, time.monotonic() - t0


def mk(name, gx, gy, r, k=KN, dtype='f16'):
    gx = np.ascontiguousarray(gx, dtype=np.float32)
    gy = np.ascontiguousarray(gy, dtype=np.float32)
    c = ab.REF._mk_case(gx, gy, r, k, [0, len(gx)], [0, len(gy)],
                        ignore_same=False, dtype=dtype)
    return (name, c)


def case_of(name, n, m, r, half=400, seed=0, dtype='f16'):
    return ab.case_of(name, n, m, DN, KN, r, ign=False, dtype=dtype,
                      seed=seed, nohit=False, same=False, bx=1, by=1, half=half)


def stats(err):
    arm = {}
    nfall = 0
    nq = {}
    vec = []
    nsca = 0
    for l in (err or '').split('\n'):
        if l.startswith('[FQ3ARM]'):
            d = dict(kv.split('=') for kv in l.split()[1:])
            arm[int(d['bid'])] = (int(d['nRes']), int(d['fall']))
        elif l.startswith('[FQ3FALL]'):
            nfall += 1
        elif l.startswith('[FQ3VEC]'):
            d = dict(kv.split('=') for kv in l.split()[1:])
            vec.append((int(d['cnt']), int(d['np'])))
        elif l.startswith('[FQ3SCA]'):
            nsca += 1
        elif l.startswith('[FQ3Q]'):
            d = dict(kv.split('=') for kv in l.split()[1:])
            nq[int(d['bid'])] = nq.get(int(d['bid']), 0) + int(d['nq'])
    return arm, nfall, nq, vec, nsca


def run1(exe, name, c, want_fall=0, want_sca=None):
    out = os.path.join(OUTD, '%s.txt' % name)
    t0 = time.monotonic()
    raw, err = ab.run(exe, c, out, BN)
    dt = time.monotonic() - t0
    if raw is None:
        print('%-14s CRASH %s' % (name, (err or '')[-400:]))
        return False
    ok, msg, det = rs.cmp_gold(raw, c)
    arm, nfall, nq, vec, nsca = stats(err)
    nres = [v[0] for v in arm.values()]
    fallv = sum(v[1] for v in arm.values())
    snq = sum(nq.values())
    bad = []
    if not ok:
        bad.append('DIFF')
    if len(arm) != BN:
        bad.append('arm=%d/%d' % (len(arm), BN))
    if fallv != 0:
        bad.append('fall_flag=%d' % fallv)
    if nfall != want_fall:
        bad.append('FALL=%d(want %d)' % (nfall, want_fall))
    if want_fall == 0:
        if snq < len(c.y):
            bad.append('sum_nq=%d!=m=%d' % (snq, len(c.y)))
    # ---- 32 B 写粒度断言（v2291 修对齐后新增）----
    if any(v % 16 != 0 for v in nres):
        bad.append('nRes%%16!=0%s' % [v for v in nres if v % 16 != 0][:3])
    if not vec:
        bad.append('vec=0(对齐分支没跑)')
    if any((c0 % 8) or (np % 8) for c0, np in vec):
        bad.append('vec-unaligned')
    if want_sca == 0 and nsca != 0:
        bad.append('sca=%d(want 0)' % nsca)
    if want_sca == 'pos' and nsca == 0:
        bad.append('sca=0(want >0)')
    print('%-22s %-4s %-6s nRes[%d..%d] sum_nq=%-5d fall=%-2d vec=%-6d sca=%-5d %5.0f ms  %s'
          % (name, 'PASS' if not bad else 'FAIL', 'ok' if ok else 'DIFF',
             min(nres) if nres else -1, max(nres) if nres else -1, snq, nfall,
             len(vec), nsca, dt * 1e3, '' if not bad else (' '.join(bad) + ' ' + det[:160])))
    return not bad


def main():
    print('=' * 116)
    print('[v2291-stress] %s   D=%d k=%d bn=%d   golden=radius_ref.golden' % (PKG, DN, KN, BN))
    print('=' * 116)
    exe, cdt = build()
    print('编译 OK  %.2f s  %s' % (cdt, os.path.basename(exe)))

    cases = []

    # ---------- 0. 判题形状原样（suite 的 csr-c5-d3k64-f16）：nRes < CH ⇒ 每查询只有 1 次追加
    #      ⇒ 必须 100% 走"向量对齐分支"（want_sca=0 断言：对齐修法在判题形状上真的被走到）
    cases.append((case_of('suite-c5-d3k64-f16', 4096, 1280, 6.0,
                          seed=(zlib.crc32(b'csr-c5-d3k64-f16') & 0xFFFF) + 7), 0, 0))

    # ---------- 1. 大 shape 主用例（n=61440 / m=5120）----------
    cases.append((case_of('stress-n61440-m5120', 61440, 5120, 13.0, seed=1101), 0))

    # ---------- 2. 距离判据精确边界：d2 == 0 / d2 == r^2 / d2 略大 ----------
    r = 8.0
    P = []
    for ax in range(3):
        for s in (-1.0, 1.0):
            for d in (7.0, 7.5, 8.0, 8.5):
                v = [0.0, 0.0, 0.0]
                v[ax] = s * d
                P.append(v)
    P.append([0.0, 0.0, 0.0])                  # d2 == 0（同点，ign=0 ⇒ 命中）
    P.append([4.0, 4.0, 4.0])                  # d2 = 48 < 64
    P.append([8.0, 0.5, 0.0])                  # d2 = 64.25 > 64（略大）
    P.append([0.5, 8.0, 0.5])                  # d2 = 64.5  > 64
    Q = [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [-8.0, 0.0, 0.0], [0.0, -8.0, 0.0]]
    # bn=40 时只有"有查询的核"会起驻留臂（真机 blockDim=min(40,m)）⇒ m 必须 >= 40，
    #   否则少于 40 个 slab 有活核，落空 slab 的查询行没人写（本机驱动固定起 40 线程，会假暴露）。
    Q = Q * 16
    cases.append((mk('bnd-dist', P, Q, r), 0))

    # ---------- 3. slab 边界：xlo=-60, xhi=-52 ⇒ sp=(8+2)*0.025=0.25, slo_4 = -60 恰为边界 ----------
    #      查询 x 落在 slo_4 = xlo-1+4*0.25 = xlo 上（下边界）与 xhi 上（上边界）
    xs = [-60.0, -52.0]
    P, Q = [], []
    for x in xs:
        for dy in (0.0, 0.5):
            Q.append([x, dy, 0.0])
            for dx in (-2.0, -1.5, 0.0, 1.5, 2.0):
                for dz in (0.0, 0.5):
                    P.append([x + dx, dy, dz])
    cases.append((mk('bnd-slab', P, Q * 16, 2.0), 0))

    # ---------- 4. 全局 x 极值（min/max 折叠精确性回归）+ 盒边界 ----------
    rng = np.random.default_rng(4242)
    P = ab.cloud(rng, 8192, DN, 400)
    Q = ab.cloud(rng, 640, DN, 400)
    Q[0, 0] = -200.0                            # 恰好是全局最小 x
    Q[1, 0] = 200.0                             # 恰好是全局最大 x
    P[0] = Q[0] + np.float32(np.array([-1.0, 0.0, 0.0]))   # 距离恰为 r ⇒ 命中
    P[1] = Q[1] + np.float32(np.array([1.0, 0.0, 0.0]))
    P[2] = np.float32(np.array([-200.0, 0.0, 0.0]))
    cases.append((mk('bnd-extremes', P, Q, 1.0), 0))

    # ---------- 5. n / m 尾块（n=4097，m=513）----------
    cases.append((case_of('bnd-tail-n4097-m513', 4097, 513, 13.0, seed=1102), 0))

    # ---------- 6. 满 K 截断 + 查询批边界（m=1280）----------
    cases.append((case_of('bnd-fullk-dense', 729, 1280, 3.0, half=4, seed=1103), 0))

    # ---------- 7. 强制回退：r=60 ⇒ 驻留必然溢出 ⇒ 流式回退（要求 0 diff）----------
    cases.append((case_of('fb-overflow', 61440, 512, 60.0, seed=1104), None))

    npass = 0
    for cs in cases:
        name, c = cs[0]
        wf, wsc = cs[1], (cs[2] if len(cs) > 2 else None)
        okr = run1(exe, name, c, want_fall=0, want_sca=wsc) if wf == 0 else run1_any(exe, name, c)
        npass += 1 if okr else 0
    print('-' * 116)
    print('压测 %d/%d PASS' % (npass, len(cases)))
    print('RESULT: %s' % ('PASS' if npass == len(cases) else 'FAIL'))


def run1_any(exe, name, c):
    """回退用例：只要求 0 diff、确实发生过回退，且行内追加的两条分支都真的跑过。"""
    out = os.path.join(OUTD, '%s.txt' % name)
    t0 = time.monotonic()
    raw, err = ab.run(exe, c, out, BN)
    dt = time.monotonic() - t0
    if raw is None:
        print('%-22s CRASH %s' % (name, (err or '')[-400:]))
        return False
    ok, msg, det = rs.cmp_gold(raw, c)
    arm, nfall, nq, vec, nsca = stats(err)
    nres = [v[0] for v in arm.values()]
    bad = []
    if not ok:
        bad.append('DIFF')
    if len(arm) != BN:
        bad.append('arm=%d/%d' % (len(arm), BN))
    if nfall <= 0:
        bad.append('no-fallback')
    if any(v % 16 != 0 for v in nres):
        bad.append('nRes%%16!=0')
    if any((c0 % 8) or (np % 8) for c0, np in vec):
        bad.append('vec-unaligned')
    if not vec:
        bad.append('vec=0(对齐分支没跑)')
    if nsca == 0:
        bad.append('sca=0(非对齐分支没跑)')
    print('%-22s %-4s %-6s nRes[%d..%d] fall=%-2d vec=%-6d sca=%-5d %5.0f ms  %s'
          % (name, 'PASS' if not bad else 'FAIL', 'ok' if ok else 'DIFF',
             min(nres) if nres else -1, max(nres) if nres else -1, nfall, len(vec), nsca,
             dt * 1e3, '' if not bad else (' '.join(bad) + ' ' + det[:160])))
    return not bad


if __name__ == '__main__':
    main()
