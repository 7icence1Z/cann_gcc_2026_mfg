# -*- coding: utf-8 -*-
# =====================================================================
# [secgate] A/B 逐字节对拍：v333-secgate（seg 保序 64 点块门控） vs v328-vecgate-fp16（出厂标量）
#
# 为什么必须自建这套东西（不是"再跑一遍 hostsim"）：
#   * tools/radius_hostsim.py 只抽 [CORE-BEGIN]..[CORE-END]、且**绝不定义** RADIUS_HAVE_VEC
#     ⇒ 官方 hostsim 对本包的向量段**失明**（与 v326/v328 同一个陷阱）；
#   * 本地 519 条用例 bx==by 519/519、502 条 by==1 ⇒ 天然用例几乎全是 !seg，
#     一条 seg 证据都产不出来 ⇒ **用例必须自己造**（本文件 §造用例）。
#   * 官方 hostsim 的驱动不置 probe/bhead ⇒ v313 分支与 bhead 分支永远跑不到。
#
# 做法：
#   1. 从两个包里各抽 [CORE-BEGIN]..[CORE-END]（一个字符都不改）；
#   2. 基线 TU 用 v328 的 CORE 段、**不给** RADIUS_HAVE_VEC ⇒ 出厂标量路径；
#      新 TU 用 v333 的 CORE 段、给 `#define RADIUS_HAVE_VEC 1` ⇒ seg && n>=256 走新向量路径；
#      另编一份 v333 的 CORE 段**不给** define ⇒ 必须与基线逐字节相同（证明标量路径一行未动）；
#   3. 同一个用例文件、同一套 RadiusCoreArgs（含 host 的 bn/qblk/probe/bhead 组合）灌各列；
#   4. 输出逐字节比对。再编两份"猜错语义"的桩（结果落点 2 vs 8、Cast 冲次正规）各对一次
#      ⇒ 证明**无论真机是哪种语义，输出都不变**（门控只影响速度）。
#
# 用法：python -B build/research/secgate/ab.py [--quick]
# 产物：_tu_*.cpp / _*.exe / _out/ / _case.txt / ab_report.txt（全部落在本目录）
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
BASE_PKG = os.path.join(ROOT, 'ops', 'radius', 'v328-vecgate-fp16', 'op_kernel', 'radius.cpp')
NEW_PKG = os.path.join(ROOT, 'ops', 'radius', 'v333-secgate', 'op_kernel', 'radius.cpp')
SHIM = os.path.join(ROOT, 'build', 'research', 'fp16gate', 'shim_fp16.h')
DRV = os.path.join(ROOT, 'build', 'research', 'fp16gate', 'sim_driver.cpp')
OUTD = os.path.join(HERE, '_out')
CASE = os.path.join(HERE, '_case.txt')

REPORT = []


def log(s):
    REPORT.append(s)
    print(s)


# ---------------------------------------------------------------- 装配 + 编译
def shim_text():
    """fp16gate/shim_fp16.h 原样 + 一个 DataCopy 计数（量 x 搬运流量用）。"""
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        t = f.read()
    a = 'static unsigned char g_vec_ub[192 * 1024] __attribute__((aligned(32)));'
    assert t.count(a) == 1
    t = t.replace(a, a + '\nstatic long g_dc_calls = 0;\nstatic long g_dc_elems = 0;')
    b = ('inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {\n'
         '    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];\n}')
    assert t.count(b) == 1
    t = t.replace(b, 'inline void DataCopy(LocalTensor<T> dst, const GlobalTensor<T> &src, uint32_t count) {\n'
                     '    ++g_dc_calls; g_dc_elems += (long)count;\n'
                     '    for (uint32_t i = 0; i < count; ++i) dst.p[i] = src.p[i];\n}')
    return t


def driver_text():
    """fp16gate/sim_driver.cpp 原样 + GATE 行加 DC_calls/DC_elems。"""
    with io.open(DRV, 'r', encoding='utf-8') as f:
        t = f.read()
    old = ('    fprintf(stderr, "GATE A_calls=%ld A_pos=%ld A_nan=%ld B_calls=%ld B_pos=%ld B_nan=%ld\\n",\n'
           '            AscendC::g_wrm_calls[0], AscendC::g_wrm_pos[0], AscendC::g_wrm_nan[0],\n'
           '            AscendC::g_wrm_calls[1], AscendC::g_wrm_pos[1], AscendC::g_wrm_nan[1]);')
    assert t.count(old) == 1, 'GATE 打印行对不上（driver 被改过？）'
    new = ('    fprintf(stderr, "GATE A_calls=%ld A_pos=%ld A_nan=%ld B_calls=%ld B_pos=%ld B_nan=%ld"\n'
           '            " DC_calls=%ld DC_elems=%ld\\n",\n'
           '            AscendC::g_wrm_calls[0], AscendC::g_wrm_pos[0], AscendC::g_wrm_nan[0],\n'
           '            AscendC::g_wrm_calls[1], AscendC::g_wrm_pos[1], AscendC::g_wrm_nan[1],\n'
           '            AscendC::g_dc_calls, AscendC::g_dc_elems);')
    return t.replace(old, new)


_DCACHE = {}


def compose_tu(kernel, define_vec, tag, extra_defs=None):
    key = (kernel, define_vec, tuple(extra_defs or ()))
    if key in _DCACHE:
        return _DCACHE[key]
    core = SIM.extract_core(kernel)
    drv = driver_text()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [
        '// 自动生成，勿手改（build/research/secgate/ab.py）  tag=%s' % tag,
        SIM.PRELUDE,
        SIM.HELPER,
        SIM.HALF_REF,
        shim_text(),
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if define_vec else '// RADIUS_HAVE_VEC 未定义（基线列）',
        core,
        drv,
    ]
    tu = os.path.join(HERE, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(HERE, '_%s.exe' % tag)
    cmd = [GXX, '-O2', '-std=c++17', '-w'] + list(extra_defs or ()) + ['-o', exe, tu]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    _DCACHE[key] = exe
    return exe


# ---------------------------------------------------------------- 造用例
def ptr(total, parts, empty_at=None):
    """单调不减、末项 = total 的 ptr 数组（parts 段；empty_at 里的段做成空批）。"""
    p = [total * i // parts for i in range(parts)] + [total]
    for e in (empty_at or []):
        if 0 <= e < parts:
            p[e + 1] = p[e]
            for t in range(e + 2, parts + 1):     # 保持单调
                if p[t] < p[e]:
                    p[t] = p[e]
    return p


def q(name, n, m, d, k, r, ign, dtype, px, py, seed, mode='dense', spread=8, scale=1.0):
    rng = np.random.default_rng(seed)
    if mode == 'far':
        gx = (rng.uniform(-1.0, 1.0, size=(n, d)) * 1.0e4).astype(np.float32)
        gy = (rng.uniform(-1.0, 1.0, size=(m, d)) * 1.0e4).astype(np.float32)
    elif mode == 'self':
        # y[i] 恰等于 x[i]（i < min(n,m)）⇒ j == i 距离 0；ignSame 决定它算不算命中
        base = (rng.integers(-4, 5, size=(max(n, m), d)) * 0.5).astype(np.float32)
        gx = base[:n].copy()
        gy = base[:m].copy()
    elif mode == 'dup':
        vals = (rng.integers(-2, 3, size=(1, d)) * 0.5).astype(np.float32)
        gx = np.repeat(vals, n, axis=0)
        gy = np.repeat(vals, m, axis=0) + np.float32(0.25)
    else:  # dense：0.5 网格 ⇒ 命中距离大量落在 r2 边界上
        gx = (rng.integers(-spread, spread + 1, size=(n, d)) * 0.5).astype(np.float32)
        gy = (rng.integers(-spread, spread + 1, size=(m, d)) * 0.5).astype(np.float32)
    if scale != 1.0:
        gx = gx * np.float32(scale)
        gy = gy * np.float32(scale)
    if dtype == 'f16':
        gx = REF._quantize_f16(gx)
        gy = REF._quantize_f16(gy)
    return (name, REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype))


def cases(quick=False):
    L = []
    a = L.append
    # ============ A. fp32 · seg · 深坑同族（d=3 / K 大 / n 长）============
    a(q('f32-d3-k128-bx2-dense', 2048, 16, 3, 128, 2.5, 1, 'f32', ptr(2048, 2), ptr(16, 1), 301))
    a(q('f32-d3-k64-bx3-far', 2048, 16, 3, 64, 1.0, 1, 'f32', ptr(2048, 3), ptr(16, 2), 302, 'far'))
    a(q('f32-d2-k32-bx7-dense', 2100, 24, 2, 32, 2.0, 0, 'f32', ptr(2100, 7), ptr(24, 3), 303))
    a(q('f32-d3-k32-bx3-dup', 1536, 12, 3, 32, 3.0, 0, 'f32', ptr(1536, 3), ptr(12, 2), 304, 'dup'))
    # 小 K + 稠密命中：**整块过扫风险最大**的一格（基线每条查询只访问 ~K 个点）
    a(q('f32-d3-k4-bx2-dense', 2048, 16, 3, 4, 3.0, 1, 'f32', ptr(2048, 2), ptr(16, 1), 305))
    a(q('f32-d2-k8-bx3-dense', 2048, 20, 2, 8, 3.0, 1, 'f32', ptr(2048, 3), ptr(20, 2), 306))
    # 尾部块 / 块边界
    a(q('f32-d3-k32-n1025-bx2', 1025, 12, 3, 32, 2.0, 1, 'f32', ptr(1025, 2), ptr(12, 1), 307))
    a(q('f32-d3-k32-n1089-bx3', 1089, 12, 3, 32, 2.0, 1, 'f32', [0, 300, 700, 1089], ptr(12, 2), 308))
    a(q('f32-d3-k32-n64-bx2', 64, 8, 3, 32, 2.0, 0, 'f32', ptr(64, 2), ptr(8, 1), 309))
    a(q('f32-d3-k32-n255-bx2', 255, 8, 3, 32, 2.0, 0, 'f32', ptr(255, 2), ptr(8, 1), 310))
    a(q('f32-d3-k32-n256-bx2', 256, 8, 3, 32, 2.0, 0, 'f32', ptr(256, 2), ptr(8, 1), 311))
    a(q('f32-d3-k32-n300-bx2', 300, 8, 3, 32, 2.0, 0, 'f32', ptr(300, 2), ptr(8, 1), 312))
    # ============ B. fp16 · seg（c2/c8 同族 + fp16 臂）============
    a(q('f16-d3-k8-bx2-dense', 2048, 16, 3, 8, 2.0, 1, 'f16', ptr(2048, 2), ptr(16, 1), 401))
    a(q('f16-d3-k128-bx3-far', 2048, 16, 3, 128, 1.0, 1, 'f16', ptr(2048, 3), ptr(16, 2), 402, 'far'))
    a(q('f16-d2-k32-bx7-dense', 2100, 24, 2, 32, 2.0, 0, 'f16', ptr(2100, 7), ptr(24, 3), 403))
    a(q('f16-d3-k32-bx2-self', 1024, 20, 3, 32, 1.0, 1, 'f16', ptr(1024, 2), ptr(20, 1), 404, 'self'))
    a(q('f16-d2-k16-bx2-self', 1024, 20, 2, 16, 1.5, 0, 'f16', ptr(1024, 2), ptr(20, 1), 405, 'self'))
    # fp16 次正规坐标（|v| < 6.1e-5）：CAST_NONE 精确加宽，VEC_FAR 不能把它们淹掉
    a(q('f16-d3-k8-subnormal', 1024, 12, 3, 8, 1.0e-5, 1, 'f16', ptr(1024, 2), ptr(12, 1), 406,
        'dense', spread=1, scale=2.0e-5))
    a(q('f16-d3-k8-r0', 1024, 12, 3, 8, 0.0, 1, 'f16', ptr(1024, 2), ptr(12, 1), 407))
    a(q('f32-d3-k8-r0', 1024, 12, 3, 8, 0.0, 1, 'f32', ptr(1024, 2), ptr(12, 1), 408))
    # ============ C. 批结构退化（空批 / 越界查询 / bx<by / bx>by）============
    a(q('f32-d3-k32-bx3-emptyb1', 1536, 12, 3, 32, 2.0, 1, 'f32',
        ptr(1536, 3, empty_at=[1]), ptr(12, 2), 501))
    a(q('f16-d3-k32-bx2-emptyb0', 1024, 12, 3, 32, 2.0, 0, 'f16',
        [0, 0, 1024], ptr(12, 2), 502))
    # by > bx ⇒ 越界查询（b >= bx）走 [v318] 钳末批
    a(q('f32-d3-k32-bx2-by4', 1024, 12, 3, 32, 2.0, 1, 'f32', ptr(1024, 2), ptr(12, 4), 503))
    a(q('f16-d3-k32-bx2-by4', 1024, 12, 3, 32, 2.0, 1, 'f16', ptr(1024, 2), ptr(12, 4), 504))
    a(q('f32-d3-k8-bx1-by2', 1024, 8, 3, 8, 2.0, 1, 'f32', ptr(1024, 1), ptr(8, 2), 505))
    a(q('f32-d3-k32-bx3-by1', 1536, 12, 3, 32, 2.0, 0, 'f32', ptr(1536, 3), ptr(12, 1), 506))
    # 每条查询独占一批（py 逐项 +1）
    a(q('f32-d3-k16-bx2-perquery', 1024, 12, 3, 16, 2.0, 1, 'f32', ptr(1024, 2),
        list(range(13)), 507))
    # 极短（< 256 ⇒ 仍走标量，必须是逐字节 no-op 的对照格）
    a(q('f32-d3-k8-n63', 63, 6, 3, 8, 2.0, 0, 'f32', ptr(63, 2), ptr(6, 1), 508))
    a(q('f32-d3-k8-n17-bx3', 17, 6, 3, 8, 2.0, 1, 'f32', [0, 5, 11, 17], ptr(6, 2), 509))
    # 大一点：多 VEC_QB 批（QB=16）⇒ m > 16
    a(q('f32-d3-k64-bx2-m40', 2048, 40, 3, 64, 2.0, 1, 'f32', ptr(2048, 2), ptr(40, 3), 510))
    a(q('f16-d2-k32-bx2-m40', 2048, 40, 2, 32, 2.0, 0, 'f16', ptr(2048, 2), ptr(40, 3), 511))
    if quick:
        return L[:8]
    return L


# ---------------------------------------------------------------- 跑
VARIANTS = [
    # (bn, qblk, probe, bhead) —— 覆盖 host 可能下发的组合（seg 下 probe/bhead 互斥，但四种都要能跑）
    (1, 0, 0, 0),
    (1, 0, 1, 0),          # v313 三区探针（fp32 + k<64 + d<=2 + n<131072 的格会走到）
    (1, 0, 0, 1),          # gate322 门内 = `B ++ A ++ C`
    (1, 0, 1, 1),          # 逻辑上不该出现，但实现必须能跑
    (3, 0, 1, 1),
    (7, 2, 0, 1),
]


def run(exe, out, bn, qblk, probe, bhead):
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
    for tok in (g or '').split()[1:]:
        k, v = tok.split('=')
        d[k] = int(v)
    return d


# ---------------------------------------------------------------- 工作模型（独立复算，用于成本估算）
def sim_walk(case, probe, bhead, bn):
    """独立复算基线标量路径的**访问点数**与**逐槽命中**，再与 kernel 输出对账。

    ⇒ 输出的命中序列必须与 kernel（两列相同）逐槽一致，否则本模型不可信（直接报错）。
    """
    k = case.k
    n = int(case.x.shape[0])
    m = int(case.y.shape[0])
    x = np.ascontiguousarray(case.x, np.float32)
    y = np.ascontiguousarray(case.y, np.float32)
    px = list(case.ptr_x)
    py = list(case.ptr_y)
    bx = len(px) - 1
    by = len(py) - 1
    r2 = np.float32(case.r * case.r) if case.r > 0.0 else np.float32(0.0)
    can = (case.r > 0.0) or (float(r2) > 0.0)
    out = []
    visits = 0
    for i in range(m):
        b = 0
        for t in range(by):
            if py[t] <= i:
                b = t
        xb = 0
        xbe = 0
        if (bx > 1 or by > 1):
            if b >= bx:
                b = bx - 1
            xb = px[b]
            xbe = px[b + 1]
        seg = []
        if can and k > 0:
            if probe and xbe > xb and n > 0:
                c = 0
                j = xb
                while j < xbe and c < k:
                    visits += 1
                    if not (case.ignore_same and j == i):
                        d0 = x[j, 0] - y[i, 0]
                        d1 = x[j, 1] - y[i, 1]
                        d2 = np.float32(d0 * d0 + d1 * d1)
                        if x.shape[1] == 3:
                            dz = x[j, 2] - y[i, 2]
                            d2 = np.float32(d2 + np.float32(dz * dz))
                        if d2 <= r2:
                            c += 1
                    j += 1
                ch = min(c, k)
                seg = [(0, n, ch), (xbe, n, k), (0, xb, k)]
            else:
                p0 = xbe if bhead else n
                p1 = n if bhead else xb
                seg = [(xb, p0, k), (0, p1, k)]
        got = []
        for (lo, hi, cap) in seg:
            for j in range(lo, hi):
                if len(got) >= cap:
                    break
                visits += 1
                if case.ignore_same and j == i:
                    continue
                d0 = x[j, 0] - y[i, 0]
                d1 = x[j, 1] - y[i, 1]
                d2 = np.float32(d0 * d0 + d1 * d1)
                if x.shape[1] == 3:
                    dz = x[j, 2] - y[i, 2]
                    d2 = np.float32(d2 + np.float32(dz * dz))
                if d2 <= r2:
                    got.append(j)
                    if len(got) >= cap:
                        break
        out.append(got)
    return visits, out


def main():
    quick = '--quick' in sys.argv
    os.makedirs(OUTD, exist_ok=True)

    log('=' * 86)
    log('[secgate] A/B：v333-secgate（seg 向量门控） vs v328-vecgate-fp16（出厂标量）')
    log('=' * 86)
    for p in (BASE_PKG, NEW_PKG, SHIM, DRV):
        log('  src %s  %d B' % (os.path.relpath(p, ROOT).replace('\\', '/'), os.path.getsize(p)))

    log('\n-- 编译五份 TU --')
    exes = {
        'base':      compose_tu(BASE_PKG, False, 'base'),            # v328 标量（判据）
        'novec':     compose_tu(NEW_PKG, False, 'novec'),            # v333 标量（必须 == base）
        'vec_land8': compose_tu(NEW_PKG, True, 'vec_land8'),         # 真机最可能的落点
        'vec_land2': compose_tu(NEW_PKG, True, 'vec_land2', ['-DFPGATE_LAND=2']),
        'vec_flush': compose_tu(NEW_PKG, True, 'vec_flush', ['-DFPGATE_FLUSH=1']),
    }
    for k in exes:
        log('  %-9s -> %s' % (k, os.path.basename(exes[k])))

    cs = cases(quick)
    nfail = 0
    ncmp = 0
    gate_rows = []
    work_rows = []
    log('\n-- A/B（五列必须逐字节相同；%d 用例 x %d host 组合）--' % (len(cs), len(VARIANTS)))
    log('%-26s %5s %4s %4s %3s %3s %4s  %s' % ('case', 'n', 'm', 'bx', 'by', 'k', 'D', 'result'))
    for name, case in cs:
        REF.dump_case(case, CASE)
        n = int(case.x.shape[0])
        m = int(case.y.shape[0])
        bx = len(case.ptr_x) - 1
        by = len(case.ptr_y) - 1
        bad = []
        gate_seen = None
        i_visits = None
        for (bn, qblk, probe, bhead) in VARIANTS:
            tag = 'b%d_q%d_p%d_h%d' % (bn, qblk, probe, bhead)
            ob = os.path.join(OUTD, '%s.%s.base.txt' % (name, tag))
            data, err, _ = run(exes['base'], ob, bn, qblk, probe, bhead)
            if data is None:
                bad.append('%s:base %s' % (tag, err))
                continue
            for col in ('novec', 'vec_land8', 'vec_land2', 'vec_flush'):
                ov = os.path.join(OUTD, '%s.%s.%s.txt' % (name, tag, col))
                d2, err2, gate = run(exes[col], ov, bn, qblk, probe, bhead)
                if d2 is None:
                    bad.append('%s:%s %s' % (tag, col, err2))
                    continue
                ncmp += 1
                if col == 'vec_land8' and gate:
                    gate_seen = gate
                if d2 != data:
                    n1 = sum(1 for a1, b1 in zip(data.split(), d2.split()) if a1 != b1)
                    bad.append('%s:%s 差(%d token)' % (tag, col, n1))
            # 工作模型对账（只做一次，用第一个组合）
            if i_visits is None:
                v, model = sim_walk(case, probe, bhead, bn)
                kw = case.k
                toks = data.split()
                # 输出格式：line1=E, line2=row0, line3=row1
                E = int(toks[0])
                r1 = [int(t) for t in toks[1 + E:1 + 2 * E]]
                ok_model = True
                for i in range(m):
                    row = r1[i * kw:(i + 1) * kw]
                    exp = list(model[i]) + [-1] * (kw - len(model[i]))
                    if row != exp:
                        ok_model = False
                        break
                if not ok_model:
                    bad.append('工作模型与 kernel 输出不符（模型不可信，成本数字作废）')
                i_visits = v
        ok = not bad
        if not ok:
            nfail += 1
        log('%-26s %5d %4d %4d %3d %3d %4d  %s' % (
            name, n, m, bx, by, case.k, case.x.shape[1],
            'OK' if ok else 'DIFF ' + '; '.join(bad[:3])))
        if gate_seen:
            g = parse_gate(gate_seen)
            gate_rows.append((name, g))
            if i_visits:
                work_rows.append((name, i_visits, g))

    log('\n  对拍点 %d 个（%d 用例 x %d 组合 x 4 列）；DIFF 用例 %d 个' % (
        ncmp, len(cs), len(VARIANTS), nfail))

    log('\n-- 门控开合 + 搬运量（本地桩唯一能读；真机读不到）--')
    log('%-26s %8s %8s %7s %8s %9s %9s %10s' % (
        'case', 'A_tot', 'A_pos', 'open%', 'qchunk', 'chunks', 'visits', 'x_elems'))
    for (name, g) in gate_rows:
        at = g.get('A_calls', 0)
        ap = g.get('A_pos', 0)
        v = dict((r[0], r[1]) for r in work_rows).get(name, 0)
        dc = g.get('DC_calls', 0)
        de = g.get('DC_elems', 0)
        log('%-26s %8d %8d %6.1f%% %8d %9d %9d %10d' % (
            name, at, ap, (100.0 * ap / at) if at else 0.0, at // 16 if at else 0, dc, v, de))

    # ---- 成本模型 ----
    # 常数来源（写清是谁算的，见 NOTES §3/§7）：
    #   300 cycle/点 = v331 在用例 4 上把标量复核归因出的"每点 GM 依赖链"单价；
    #   3   cycle/点 = 门控层单价：按 v331 的"向量臂 38 ms、指令下限 1.65 ms、放大 23×"折算
    #                 ⇒ 每个 (查询,chunk) ≈ 8 向量 op + 2 归约 + 2 屏障 ≈ 2900 cycle ≈ 2.8 cycle/点。
    # 复核点数取上界 min(visits, 64*开门块数)：标量臂**到 cap 就 break**，所以复核点数不可能超过
    #   基线的访问点数（基线走的是同一序列，只是不跳关门块）⇒ 早退型用例不会被重复计数。
    log('\n-- 成本模型（cycles；300 = 标量 GM 依赖链/点【v331 实测】、3 = 门控层每点【v331 折算】）--')
    log('%-26s %10s %10s %10s %8s' % ('case', 'base_cyc', 'new_cyc', 'ratio', 'verdict'))
    for (name, v, g) in work_rows:
        dd = 3
        for (nm, c) in cs:
            if nm == name:
                dd = int(c.x.shape[1])
        pts_new = g.get('DC_elems', 0) // max(dd, 1)
        recheck = min(v, 64 * g.get('A_pos', 0))
        base_cyc = v * 300.0
        new_cyc = pts_new * 3.0 + recheck * 300.0
        r = (new_cyc / base_cyc) if base_cyc > 0 else 0.0
        log('%-26s %10.0f %10.0f %10.2f %8s' % (
            name, base_cyc, new_cyc, r, 'FASTER' if r < 0.95 else ('SLOWER' if r > 1.05 else 'SAME')))

    log('\nRESULT: %s' % ('PASS  seg 向量路径与出厂标量逐字节相同（5 列 = 4 种桩语义 + 标量自比，%d host 组合）'
                          % len(VARIANTS) if nfail == 0 else 'FAIL  %d 个用例不一致' % nfail))
    with io.open(os.path.join(HERE, 'ab_report.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(REPORT) + '\n')
    return 0 if nfail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
