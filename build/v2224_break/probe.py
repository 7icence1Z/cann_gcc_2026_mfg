# -*- coding: utf-8 -*-
"""v2224-c6-break 机制触达探针（临时包，用完即删；正式包一个字节都不碰）。

要证明的事（AGENTS ⑳：门禁全跑 bn=1，任何"每核/宽链形态"类新分支必须另证触发）：
  ① c6 同形用例**真的进了** `RadiusUbDirect`（`ent` > 0），且 `alN / kk32` 与台账一致；
  ② 新快路（`P = 256` 的两个批量体）**被执行**（`pr8 / pr4` 计数 > 0）；
  ③ 被新快路吃掉的查询占**全部查询的 100%**（`q8 + q4 + slow == gn`），
     且 `slow`（落进慢路阶梯的查询）为 0 ⇒ c6 在判题密度下**不付慢路代价**；
  ④ 顺带跑一条**稀疏**用例（r 小 ⇒ 大量未凑满）证明阶梯仍被走到、结果仍逐字节等于 golden。
"""
import importlib.util
import io
import os
import shutil
import sys
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2224-c6-break')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2224-probe-tmp')
LOG = os.path.join(ROOT, 'build', 'v2224_break', '_probe.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

HEAD = r'''
// ===== [v2224 PROBE] 快路触达计数（仅临时探针包，绝不进正式包）=====
#include <cstdio>
static long long gPbEnt = 0, gPbGn = 0, gPbQ8 = 0, gPbQ4 = 0,
                  gPbPr8 = 0, gPbPr4 = 0, gPbFast = 0, gPbSlow = 0;
static long gPbN = -1, gPbM = -1, gPbK = -1, gPbD = -1, gPbNq = -1, gPbAlN = -1;
static void V2224ProbeEnt(long n, long m, long k, int d) {
    if (gPbN < 0) { gPbN = n; gPbM = m; gPbK = k; gPbD = d; }
}
struct V2224ProbeDump {
    ~V2224ProbeDump() {
        void *fp = (void *)fopen("__LOG__", "a");
        if (!fp) { return; }
        fprintf((FILE *)fp,
                "n=%ld m=%ld k=%ld D=%ld nq/core=%ld alN=%ld | ent=%lld gn=%lld "
                "pr8=%lld q8=%lld pr4=%lld q4=%lld fast=%lld slow=%lld\n",
                gPbN, gPbM, gPbK, gPbD, gPbNq, gPbAlN,
                gPbEnt, gPbGn, gPbPr8, gPbQ8, gPbPr4, gPbQ4, gPbFast, gPbSlow);
        fclose((FILE *)fp);
    }
} gPd;
'''.replace('__LOG__', LOG.replace('\\', '/'))

INJ = [
    # ① 进 `RadiusUbDirect`（c6 臂）+ 记形状
    ('    for (int32_t j = 0; j < 8; ++j) { ixi.SetValue((uint32_t)j, j); }',
     '    __atomic_fetch_add(&gPbEnt, 1, __ATOMIC_RELAXED);\n'
     '    V2224ProbeEnt((long)a.n, (long)a.m, (long)a.k, (int)DD);\n'
     '    for (int32_t j = 0; j < 8; ++j) { ixi.SetValue((uint32_t)j, j); }'),
    # ② 组入口：Σgn / 每核 nq / alN / kk32
    ('        const int64_t gn = ((nq - gb) < GRP) ? (nq - gb) : GRP;',
     '        const int64_t gn = ((nq - gb) < GRP) ? (nq - gb) : GRP;\n'
     '        __atomic_fetch_add(&gPbGn, (long long)gn, __ATOMIC_RELAXED);\n'
     '        if (gPbNq < 0) { gPbNq = (long)nq; gPbAlN = (long)alN; }'),
    # ③ 新快路 Tb=8 体（P = 256 的那一行本身）
    ('            for (int32_t t = 0; t < 8; ++t) { Adds(d2b[t * 256u], c0, -y0v[t], 256u); }',
     '            __atomic_fetch_add(&gPbPr8, 1, __ATOMIC_RELAXED);\n'
     '            __atomic_fetch_add(&gPbQ8, 8, __ATOMIC_RELAXED);\n'
     '            for (int32_t t = 0; t < 8; ++t) { Adds(d2b[t * 256u], c0, -y0v[t], 256u); }'),
    # ④ 新快路 Tb=4 体
    ('            for (int32_t t = 0; t < 4; ++t) { Adds(d2b[t * 256u], c0, -y0v[t], 256u); }',
     '            __atomic_fetch_add(&gPbPr4, 1, __ATOMIC_RELAXED);\n'
     '            __atomic_fetch_add(&gPbQ4, 4, __ATOMIC_RELAXED);\n'
     '            for (int32_t t = 0; t < 4; ++t) { Adds(d2b[t * 256u], c0, -y0v[t], 256u); }'),
    # ⑤ 池内速路（对 kk 的钳位：`kk32` 已存在）——fast 标记数
    ('            fastMask |= (bmask << (uint32_t)qb);',
     '            fastMask |= (bmask << (uint32_t)qb);\n'
     '            for (int32_t t = 0; t < 8; ++t) {\n'
     '                if (selvV[t] >= (uint64_t)kk32) { __atomic_fetch_add(&gPbFast, 1, __ATOMIC_RELAXED); }\n'
     '            }'),
    ('            fastMask |= (bmask4 << (uint32_t)qb);',
     '            fastMask |= (bmask4 << (uint32_t)qb);\n'
     '            for (int32_t t = 0; t < 4; ++t) {\n'
     '                if (selv4[t] >= (uint64_t)kk32) { __atomic_fetch_add(&gPbFast, 1, __ATOMIC_RELAXED); }\n'
     '            }'),
    # ⑥ 落进慢路阶梯的查询数
    ('        int32_t still[GRP];',
     '        __atomic_fetch_add(&gPbSlow, (long long)nbad, __ATOMIC_RELAXED);\n'
     '        int32_t still[GRP];'),
]

# 本地 fixture = `ab2dt.cloud`：坐标 = `rng.integers(-half, half+1) * 0.5`（`half=400`）
#   ⇒ 每维 **801** 个位置（[-200,200] 步长 0.5）⇒ 2D 共 801² = **641 601** 个格位
#     （源码注释写的 "160801 个格位" 是按 401 个位置算的，**少算 4 倍**，本脚本按 801² 算）
#   ⇒ 单点命中率 q(r) ≈ πr² / (4·160 000/4)… 精确写：q = (格位数 within r)/641601 ≈ πr²/160 400
#   ⇒ r=6（口令常态）q≈0.0007；判题 c6 的 q 未知 ⇒ 扫一整条密度曲线，
#      实测「快路覆盖率 vs q」，为 NOTES.md 的预登记反证条件定阈值。
SITES = 641601.0
CASES = [
    # name                  n    m     d  k   r      bn
    ('q20-n6000-k5',     6000, 4320, 2, 5, 101.0, 40),   # q~0.200
    ('q10-n6000-k5',     6000, 4320, 2, 5,  71.4, 40),   # q~0.100
    ('q049-n6000-k5',    6000, 4320, 2, 5,  50.0, 40),   # q~0.049
    ('q025-n6000-k5',    6000, 4320, 2, 5,  36.0, 40),   # q~0.025
    ('q012-n6000-k5',    6000, 4320, 2, 5,  25.3, 40),   # q~0.012
    ('q005-n6000-k5',    6000, 4320, 2, 5,  16.0, 40),   # q~0.005
    ('q0007-n6000-k5',   6000, 4320, 2, 5,   6.0, 40),   # q~0.0007（口令常态）
    ('q10-n8192-k7',     8192, 4320, 2, 7,  71.4, 40),   # q~0.100 + k/n 上界
]


def qt(r):
    """单点命中率（按格子数算，格点间距 0.5 ⇒ 单位面积 4 格）。"""
    return 3.141592653589793 * (2.0 * r) * (2.0 * r) / SITES


def pred_cov(k, q, w=256):
    """快路覆盖率预测：Poisson(λ = w·q) 下 P(X ≥ k)。"""
    lam = w * q
    s, t = 0.0, 1.0
    for i in range(k):
        if i > 0:
            t *= lam / i
        s += t
    return max(0.0, 1.0 - s * 2.718281828459045 ** (-lam))


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    anchor = 'struct RadiusCoreArgs {'
    assert t.count(anchor) == 1, 'core 起点锚点命中 %d 次' % t.count(anchor)
    t = t.replace(anchor, HEAD + '\n' + anchor)
    for old, new in INJ:
        assert t.count(old) == 1, '插桩锚点命中 %d 次: %r' % (t.count(old), old[:70])
        t = t.replace(old, new)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    print('探针包: %s' % DST)

    spec = importlib.util.spec_from_file_location(
        'rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
    rs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rs)
    exe, cdt = rs.build_exe('v2224-probe-tmp', '_probe')
    print('编译: OK  %.2f s  (%s)' % (cdt, os.path.basename(exe)))

    if os.path.exists(LOG):
        os.remove(LOG)
    rows = []
    for name, n, m, d, k, r, bn in CASES:
        c = rs.ab.case_of(name, n, m, d, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(rs.OUTD, 'v2224-probe_%s.txt' % name)
        raw, err = rs.ab.run(exe, c, out, bn)
        if raw is None:
            print('%-26s b%-2d CRASH %s' % (name, bn, (err or '')[-200:]))
            rows.append((name, bn, 'CRASH', None))
            continue
        ok, msg, det = rs.cmp_gold(raw, c)
        print('%-26s b%-2d %s  %s' % (name, bn, 'PASS' if ok else 'FAIL',
                                      (msg or '')[:60]))
        rows.append((name, bn, 'PASS' if ok else 'FAIL', det))

    print('-' * 132)
    print('%-20s %3s %4s %2s %6s %5s | %5s %4s %5s %4s | %5s %5s | %5s %5s %6s  %s' %
          ('case', 'bn', 'ent', 'k', 'gn', 'nqc', 'pr8', 'q8', 'pr4', 'q4',
           'fast', 'slow', 'q~', 'pred', 'meas', '检查'))
    txt = io.open(LOG, encoding='utf-8', errors='replace').read().strip().split('\n')
    lines = [l for l in txt if l.strip()]
    assert len(lines) == len(CASES), '日志行数 %d != 用例数 %d' % (len(lines), len(CASES))
    for i, ln in enumerate(lines):
        f = dict(kv.split('=', 1) for kv in ln.replace('|', ' ').split() if '=' in kv)
        gn = int(f['gn']) or 1
        cov = int(f['fast']) * 100.0 / gn
        tot = int(f['q8']) + int(f['q4']) + int(f['slow'])
        rr, kk = CASES[i][5], CASES[i][4]
        ok = (int(f['q8']) + int(f['q4']) == int(f['gn'])      # 每条查询都过了新快路批量体
              and int(f['fast']) + int(f['slow']) == int(f['gn'])  # 快/慢二分类恰好覆盖全部查询
              and int(f['ent']) == CASES[i][6])                    # 40 核全进 `RadiusUbDirect`
        print('%-20s %3d %4s %2s %6s %5s | %5s %4s %5s %4s | %5s %5s | %5.4f %5.1f%% %5.1f%% %s' %
              (CASES[i][0], CASES[i][6], f['ent'], f['k'], f['gn'], f['nq/core'],
               f['pr8'], f['q8'], f['pr4'], f['q4'], f['fast'], f['slow'],
               qt(rr), 100.0 * pred_cov(kk, qt(rr)), cov,
               'OK' if ok else 'BADCOVER(q8+q4+slow!=gn 或 ent!=bn)'))
    shutil.rmtree(DST)
    print('临时探针包已删除: %s  (存在=%s)' % (DST, os.path.isdir(DST)))
    bad = [r for r in rows if r[2] != 'PASS']
    print('RESULT: %s' % ('PASS' if not bad else 'FAIL'))


if __name__ == '__main__':
    main()
