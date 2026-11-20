# -*- coding: utf-8 -*-
# =====================================================================
# [fp16gate] A/B 逐字节对拍：v328-vecgate-fp16（向量路径）vs v325-multiplex（出厂标量）
#
# 做法（与 build/research/vecseg/xcheck.py 同一套路，不碰真机、不碰待提交包）：
#   1. 从两个包里各抽 [CORE-BEGIN]..[CORE-END]（一个字符都不改）；
#   2. 基线 TU **不给** RADIUS_HAVE_VEC；新 TU 给 `#define RADIUS_HAVE_VEC 1`；
#   3. 同一个用例文件、同一套 RadiusCoreArgs（含 host 的 qblk/probe/bhead 组合）灌两列；
#   4. 输出逐字节比对。另外编两份"猜错语义"的桩（结果落点 2 vs 8、Cast 冲次正规）再对一次
#      ⇒ 证明**无论真机是哪种语义，输出都不变**（门只影响速度）。
#
# 用法：python -B build/research/fp16gate/ab.py [--quick] [--nofp32]
# 产物：_tu_*.cpp / _*.exe / _out/ / ab_report.txt（全部落在本目录）
# =====================================================================
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import numpy as np


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = _load(os.path.join(ROOT, 'tools', 'radius_ref.py'), 'radius_ref')
SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')

GXX = r'C:\mingw64\bin\g++.exe'
BASE_PKG = os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp')
NEW_PKG = os.path.join(ROOT, 'ops', 'radius', 'v328-vecgate-fp16', 'op_kernel', 'radius.cpp')
SHIM = os.path.join(HERE, 'shim_fp16.h')
DRV = os.path.join(HERE, 'sim_driver.cpp')
OUTD = os.path.join(HERE, '_out')
CASE = os.path.join(HERE, '_case.txt')

REPORT = []


def log(s):
    REPORT.append(s)
    print(s)


# ---------------------------------------------------------------- 装配 + 编译
def compose_tu(kernel, define_vec, tag):
    core = SIM.extract_core(kernel)
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [
        '// 自动生成，勿手改（build/research/fp16gate/ab.py）  tag=%s' % tag,
        SIM.PRELUDE,
        SIM.HELPER,
        SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if define_vec else '// RADIUS_HAVE_VEC 未定义（基线列）',
        core,
        drv,
    ]
    tu = os.path.join(HERE, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(HERE, '_%s.exe' % tag)
    cmd = [GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


# ---------------------------------------------------------------- 造用例
def mk(name, n, m, d, k, r, ign, dtype, px, py, seed):
    rng = np.random.default_rng(seed)
    # 0.5 网格：命中距离大量落在 r2 边界上（测 <=、测并列），且 fp16 可精确表示
    gx = (rng.integers(-8, 9, size=(n, d)) * 0.5).astype(np.float32)
    gy = (rng.integers(-8, 9, size=(m, d)) * 0.5).astype(np.float32)
    if dtype == 'f16':
        gx = REF._quantize_f16(gx)
        gy = REF._quantize_f16(gy)
    return (name, REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype))


def half_cases(quick=False):
    """fp16 目标格 + 边界：全部 !seg（向量路径只在 !seg && n>=256 打开）"""
    L = []
    a = L.append
    # ---- 目标格：c7 形（m*k==2400、单批、fp16 d3）与 c3/c5 形（大 n）----
    a(mk('c7f-k8-d3', 300, 300, 3, 8, 1.5, False, 'f16', [0, 300], [0, 300], 101))
    a(mk('c7f-k4-d3-ign1', 600, 600, 3, 4, 1.5, True, 'f16', [0, 600], [0, 600], 102))
    # ---- n 边界：255（回退标量）/256（刚好进）/1023/1024/1025（尾块）----
    a(mk('n255-d3-k8', 255, 20, 3, 8, 2.0, False, 'f16', [0, 255], [0, 20], 103))
    a(mk('n256-d3-k8', 256, 20, 3, 8, 2.0, False, 'f16', [0, 256], [0, 20], 104))
    a(mk('n1023-d3-k8', 1023, 17, 3, 8, 2.0, False, 'f16', [0, 1023], [0, 17], 105))
    a(mk('n1024-d3-k8', 1024, 17, 3, 8, 2.0, False, 'f16', [0, 1024], [0, 17], 106))
    a(mk('n1025-d3-k8', 1025, 17, 3, 8, 2.0, False, 'f16', [0, 1025], [0, 17], 107))
    # ---- 期望进入向量路径但**不该**被门漏掉的关键形状 ----
    a(mk('big-d3-k32-ign1', 4096, 24, 3, 32, 2.5, True, 'f16', [0, 4096], [0, 24], 108))
    a(mk('big-d3-k1', 2048, 16, 3, 1, 2.0, False, 'f16', [0, 2048], [0, 16], 109))
    a(mk('big-d2-k64', 3000, 12, 2, 64, 2.2, False, 'f16', [0, 3000], [0, 12], 110))
    a(mk('big-d2-k8-r0', 1500, 9, 2, 8, 0.0, True, 'f16', [0, 1500], [0, 9], 111))
    # 半径大到几乎全开（f -> 1，门的"开"侧上界）
    a(mk('dense-d3-k8-r99', 1200, 10, 3, 8, 99.0, False, 'f16', [0, 1200], [0, 10], 112))
    # 半径极小、命中稀疏（f -> 0，门的"关"侧下界；最容易漏命中）
    a(mk('sparse-d3-k8-r01', 2000, 12, 3, 8, 0.1, False, 'f16', [0, 2000], [0, 12], 113))
    # 全部点重合（d2 恒 0）+ ignore_same
    a(mk('same-d3-k4', 700, 7, 3, 4, 0.0, True, 'f16', [0, 700], [0, 7], 114))
    if quick:
        return L
    # ---- 有 seg 的 fp16 控制格：两侧都走标量路径，必须逐字节相同 ----
    a(mk('seg-f16-d3-k8', 400, 12, 3, 8, 2.0, False, 'f16', [0, 100, 250, 400], [0, 4, 8, 12], 115))
    a(mk('seg-f16-d2-k4-ign1', 400, 12, 2, 4, 1.5, True, 'f16', [0, 100, 200, 400], [0, 3, 6, 12], 116))
    # ---- 大刀：n=8192、m=64、k=32（多块 + 多 VEC_QB 批）----
    a(mk('huge-d3-k32', 8192, 64, 3, 32, 2.5, True, 'f16', [0, 8192], [0, 64], 117))
    return L


def fp32_cases():
    """fp32 !seg：v327 的向量路径（本发一字未改）——用来**独立暴露** v327 的 tt 过滤缺陷"""
    return [
        mk('f32-d3-k4', 2000, 12, 3, 4, 2.0, False, 'f32', [0, 2000], [0, 12], 201),
        mk('f32-d3-k8-ign1', 3000, 20, 3, 8, 2.5, True, 'f32', [0, 3000], [0, 20], 202),
        mk('f32-d2-k16', 2500, 16, 2, 16, 2.0, False, 'f32', [0, 2500], [0, 16], 203),
    ]


# ---------------------------------------------------------------- 跑
VARIANTS = [
    # (bn, qblk, probe, bhead)  —— 覆盖 host 可能下发的组合
    (1, 0, 0, 0),
    (1, 4, 1, 1),
    (3, 0, 0, 0),
    (7, 2, 0, 0),
]


def run(exe, case, out, bn, qblk, probe, bhead):
    REF.dump_case(case, CASE)
    p = subprocess.run([exe, CASE, out, '0', str(bn), str(qblk), str(probe), str(bhead)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        return None, (p.stderr or p.stdout or '').strip(), None
    with io.open(out, 'rb') as f:
        data = f.read()
    gate = ''
    for line in (p.stderr or '').split('\n'):
        if line.startswith('GATE '):
            gate = line.strip()
    return data, '', gate


def parse_gate(g):
    d = {}
    for tok in g.split()[1:]:
        k, v = tok.split('=')
        d[k] = int(v)
    return d


def main():
    quick = '--quick' in sys.argv
    do_fp32 = '--nofp32' not in sys.argv
    os.makedirs(OUTD, exist_ok=True)

    log('=' * 78)
    log('[fp16gate] A/B：v328-vecgate-fp16（向量） vs v325-multiplex（出厂标量）')
    log('=' * 78)
    for p in (BASE_PKG, NEW_PKG, SHIM, DRV):
        log('  src %s  %d B' % (os.path.relpath(p, ROOT).replace('\\', '/'), os.path.getsize(p)))

    log('\n-- 编译四份 TU --')
    exes = {
        'base':      compose_tu(BASE_PKG, False, 'base'),
        'vec_land8': compose_tu(NEW_PKG, True, 'vec_land8'),
        'vec_land2': compose_tu(NEW_PKG, True, 'vec_land2'),
        'vec_flush': compose_tu(NEW_PKG, True, 'vec_flush'),
    }
    # vec_land2 / vec_flush 需要在编前改宏：本函数内联在 compose 之后太重，改用环境变量式重编
    for tag, defs in (('vec_land2', ['-DFPGATE_LAND=2']), ('vec_flush', ['-DFPGATE_FLUSH=1'])):
        tu = os.path.join(HERE, '_tu_%s.cpp' % tag)
        exe = os.path.join(HERE, '_%s.exe' % tag)
        cmd = [GXX, '-O2', '-std=c++17', '-w'] + defs + ['-o', exe, tu]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0:
            sys.stderr.write((p.stdout or '') + (p.stderr or ''))
            raise SystemExit('编译失败: %s' % tag)
    for k in exes:
        log('  %-9s -> %s' % (k, os.path.basename(exes[k])))

    cases = half_cases(quick)
    nv = 0
    nfail = 0
    gate_rows = []
    log('\n-- fp16 A/B（四列必须逐字节相同；含 host 组合 {bn}x{qblk}x{probe}x{bhead}）--')
    log('%-22s %5s %5s %5s %4s %7s  %s' % ('case', 'n', 'm', 'k', 'D', 'r', 'result'))
    for name, case in cases:
        bad = []
        gate_seen = None
        for (bn, qblk, probe, bhead) in VARIANTS:
            tag = 'b%d_q%d_p%d_h%d' % (bn, qblk, probe, bhead)
            ob = os.path.join(OUTD, '%s.%s.base.txt' % (name, tag))
            data, err, _ = run(exes['base'], case, ob, bn, qblk, probe, bhead)
            if data is None:
                bad.append('%s:base %s' % (tag, err))
                continue
            for col in ('vec_land8', 'vec_land2', 'vec_flush'):
                ov = os.path.join(OUTD, '%s.%s.%s.txt' % (name, tag, col))
                d2, err2, gate = run(exes[col], case, ov, bn, qblk, probe, bhead)
                if d2 is None:
                    bad.append('%s:%s %s' % (tag, col, err2))
                    continue
                if gate and col == 'vec_land8':
                    gate_seen = gate
                if d2 != data:
                    n1 = sum(1 for a, b in zip(data.split(), d2.split()) if a != b)
                    bad.append('%s:%s 差(%d token, 首差见 _out/)' % (tag, col, n1))
            nv += 1
        ok = not bad
        if not ok:
            nfail += 1
        log('%-22s %5d %5d %5d %4d %7.2f  %s' % (
            name, case.x.shape[0], case.y.shape[0], case.k, case.x.shape[1], case.r,
            'OK' if ok else 'DIFF ' + '; '.join(bad[:3])))
        if gate_seen:
            g = parse_gate(gate_seen)
            tot = g.get('A_calls', 0)
            gate_rows.append((name, tot, g.get('A_pos', 0), g.get('B_calls', 0), g.get('B_pos', 0),
                              g.get('A_nan', 0) + g.get('B_nan', 0)))
    log('\n  fp16: %d 用例 x %d host 组合 = %d 对拍点，DIFF 用例 %d 个' % (len(cases), len(VARIANTS), nv, nfail))

    log('\n-- 门控开合统计（本地桩唯一能读；真机读不到）--')
    log('%-22s %7s %7s %7s %7s %6s  %s' % ('case', 'A_tot', 'A_pos', 'B_tot', 'B_pos', 'nan', 'f=A_pos/A_tot'))
    for (name, tot, apos, btot, bpos, nan) in gate_rows:
        f = (apos / tot) if tot else 0.0
        log('%-22s %7d %7d %7d %7d %6d  %.4f' % (name, tot, apos, btot, bpos, nan, f))

    if do_fp32:
        log('\n-- fp32 !seg 对照（v327 的向量函数，本发一字未改）--')
        log('   ⚠️ 这一段**不是**本包的验收项：它读的是 v327 遗留的 `tt` 跨查询过滤器缺陷。')
        log('%-22s %5s %5s %4s  %s' % ('case', 'n', 'm', 'D', 'result'))
        for name, case in fp32_cases():
            bad = []
            for (bn, qblk, probe, bhead) in VARIANTS[:2]:
                tag = 'b%d_q%d_p%d_h%d' % (bn, qblk, probe, bhead)
                ob = os.path.join(OUTD, '%s.%s.base.txt' % (name, tag))
                data, err, _ = run(exes['base'], case, ob, bn, qblk, probe, bhead)
                ov = os.path.join(OUTD, '%s.%s.vec.txt' % (name, tag))
                d2, err2, gate = run(exes['vec_land8'], case, ov, bn, qblk, probe, bhead)
                if data is None or d2 is None:
                    bad.append('%s:run %s%s' % (tag, err, err2))
                    continue
                if d2 != data:
                    nb = sum(1 for a, b in zip(data.split(), d2.split()) if a != b)
                    bad.append('%s:%d token 不同' % (tag, nb))
            log('%-22s %5d %5d %4d  %s' % (name, case.x.shape[0], case.y.shape[0], case.x.shape[1],
                                           'OK(与基线同)' if not bad else 'DIFF ' + '; '.join(bad[:3])))

    log('\nRESULT: %s' % ('PASS  fp16 向量路径与出厂标量逐字节相同（4 种桩语义 x 4 种 host 组合）'
                          if nfail == 0 else 'FAIL  fp16 有 %d 个用例不一致' % nfail))
    with io.open(os.path.join(HERE, 'ab_report.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(REPORT) + '\n')
    return 0 if nfail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
