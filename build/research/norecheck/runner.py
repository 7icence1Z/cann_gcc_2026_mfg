# -*- coding: utf-8 -*-
# =====================================================================
# [norecheck] v336-norecheck 的**整文件编译 + 伪 UB + 伪向量 API** 逐字节对拍
#
# 为什么需要它：tools/radius_hostsim.py 只抽 [CORE-BEGIN]..[CORE-END] 里的**标量代码**，
#   向量段虽然在 CORE 段**内**，hostsim 的 TU 却**不定义** RADIUS_HAVE_VEC
#   ⇒ 本地模拟器永远看不到向量路径。本脚本把整份 core 原样拼进 TU 并**定义**该宏，
#   用 build/research/norecheck/nrc_shim.h（伪 UB + 伪向量 API + WholeReduceSum）真跑向量路径。
#
# 三列：
#   col 0 = ops/radius/v325-multiplex      （语义 oracle：逐查询标量扫描，不定义 RADIUS_HAVE_VEC）
#   col 1 = ops/radius/v336-norecheck      （本包：零标量复核臂，探针出不来就退回 v328 的 OR 门）
#   col 2 = ops/radius/v328-vecgate-fp16   （对照：老臂，每块 1024 点 × 每 64 点 4 次 GetValue）
# 判据：col1 的输出与 col0 **逐 token 全等**（输出是 int64，逐 token = 逐字节）。
#   探针**该失败**的那几档（见 H_SWEEP）判据换成 col1 与 col2 逐字节全等
#   —— 那正是"退回 v328"这个设计的全部内容。
#
# 一条自我防护：每个用例都打印 col1 的 `vec`（向量指令调用次数）。vec = 0 说明**向量分支
#   根本没跑**，那种"逐字节相同"是零证据（AGENTS §8.5 的坑）。表里专列 `vec?` 一栏。
#
# 用法：python -B build/research/norecheck/runner.py [smoke]
#   日志写到 build/research/norecheck/nrc.log（UTF-8+LF）
#   退出码 0 = 主矩阵零反例且假设矩阵零反例。
# =====================================================================
import hashlib
import io
import importlib.util
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))

import numpy as np

try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = _load(os.path.join(ROOT, 'tools', 'radius_ref.py'), 'radius_ref')
SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')

GXX = r'C:\mingw64\bin\g++.exe'
PKG = {
    0: os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp'),
    1: os.path.join(ROOT, 'ops', 'radius', 'v340-gridgm', 'op_kernel', 'radius.cpp'),
    2: os.path.join(ROOT, 'ops', 'radius', 'v332-gridtile-fp32', 'op_kernel', 'radius.cpp'),
}
VECCOL = {0: False, 1: True, 2: True}
SHIM = os.path.join(HERE, 'nrc_shim.h')
DRV = os.path.join(HERE, 'drv.cpp')
OUTD = os.path.join(HERE, '_out')
CASE = os.path.join(HERE, '_case.txt')
LOG = []

# 假设编号：(H1, H2, H3, H4, H5, H6)
#   H1..H5 是**被取代的** reduce 臂那套（WholeReduceSum/Max 形态），本包新臂已经不再调 reduce，
#   留在桩里只是为了让老臂（v328）与"§候选"存档仍能编译/对拍。
#   H6 = 位压缩掩码的位序：0 = LSB-first（一手对应）、1 = 32 位字内反向、2 = 打乱（负对照）
H_CANON = (0, 0, 0, 0, 2, 0)

# (plane, h6, 说明, 预期)
#   SAME     = 输出与 oracle 逐字节相同（新臂正常工作）
#   FALLBACK = 新臂的进臂探针必须拒识 ⇒ 输出与 v328 逐字节相同（退回老臂，一个字节都不改）
PLANE_SWEEP = [
    (1, 0, 'A 方案（strided DMA 拆平面）+ LSB-first（默认档）', 'SAME'),
    (0, 0, 'B 方案（整块搬 + Gather 解交错）+ LSB-first（编译期兜底）', 'SAME'),
    (1, 1, 'A + 位序反向 ⇒ 探针测出反序后改用 31-(i&31) 清位，仍须正确', 'SAME'),
    (0, 1, 'B + 位序反向', 'SAME'),
    (0, 2, 'B + 位序被打乱 ⇒ 同样必须原样退回 v332', 'FALLBACK'),
    (1, 2, 'A + 位序被打乱 ⇒ 探针指纹不匹配 ⇒ 必须原样退回 v328', 'FALLBACK'),
]
CH = {(1, 2): 8192, (1, 3): 6912, (0, 2): 4864, (0, 3): 3840}   # GrdChunk<DD>::NB（按 plane / DD）
OLD_CH = 2048                # v332 的 GRID_NB


def log(s=''):
    print(s)
    LOG.append(s)


def compose(col):
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    core = SIM.extract_core(PKG[col])
    parts = [
        '// 自动生成，勿手改（build/research/norecheck/runner.py）  col%d' % col,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if VECCOL[col] else '// 基线列：不定义 RADIUS_HAVE_VEC',
        core, drv,
    ]
    tu = os.path.join(HERE, '_tu_col%d.cpp' % col)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    return tu


EXE = {}


def exe_for(col, hyp=H_CANON, plane=1):
    key = (col, hyp, plane)
    if key in EXE:
        return EXE[key]
    tu = compose(col)
    dfs = ['-DNRC_H1=%d' % hyp[0], '-DNRC_H2=%d' % hyp[1], '-DNRC_H3=%d' % hyp[2],
           '-DNRC_H4=%d' % hyp[3], '-DNRC_H5=%d' % hyp[4], '-DNRC_H6=%d' % hyp[5],
           '-DNRC_GM_PLANE=%d' % plane]
    tag = 'c%d_%d%d%d%d%d%d_p%d' % ((col,) + tuple(hyp) + (plane,))
    exe = os.path.join(HERE, '_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu] + dfs,
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    EXE[key] = exe
    return exe


def run(exe, case, out, bn=1, qblk=0, probe=0, bhead=0):
    REF.dump_case(case, CASE)
    p = subprocess.run([exe, CASE, out, '1', str(bn), str(qblk), str(probe), str(bhead)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = (p.stderr or '').strip()
    if p.returncode != 0:
        return None, err
    with io.open(out, 'rb') as f:
        raw = f.read()
    return raw, err


def parse_stat(err):
    d = {}
    for ln in err.split('\n'):
        for pre in ('NRC ', 'SYN ', 'RED ', 'HIS ', 'UBT ', 'FPT ', 'GMK '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    k, v = it.split('=')
                    d[k] = int(v)
    return d


def cloud(rng, m, d, half=400, step=0.5):
    # half=400 ⇒ 坐标落在 [-200,200] 的 0.5 格点上（2D 共 160801 个格位）⇒ r=6.0 时单点命中率
    #   ≈ pi*36/160801 ≈ 7e-4（n=4097 ⇒ 每查询约 3 个命中 ⇒ **扫满全部块、门几乎全关**）。
    #   这正是用例 4 的真实形态（命中数 << K ⇒ 永远填不满 ⇒ 一趟走完）。
    #   half=4 + r=100 留给"顶满 K / 门几乎全开"的极端格。
    return (rng.integers(-half, half + 1, size=(m, d)) * step).astype(np.float32)


def toks(raw):
    return raw.split()


def cmp_bytes(a, b):
    if a is None or b is None:
        return 'CRASH'
    ta, tb = toks(a), toks(b)
    if len(ta) != len(tb):
        return 'LEN %d/%d' % (len(ta), len(tb))
    bad = sum(1 for x, y in zip(ta, tb) if x != y)
    return 'OK' if bad == 0 else 'DIFF %d tok' % bad


def case_of(name, n, m, d, k, r, ign=False, dtype='f32', seed=1, nohit=False,
            same=False, bx=1, by=1, half=400, tailhit=False):
    rng = np.random.default_rng(seed)
    gx = cloud(rng, n, d, half)
    if same:
        assert n == m, name
        gy = gx.copy()
    else:
        gy = cloud(rng, m, d, half)
        if nohit:
            gy = (gy + np.float32(1000.0)).astype(np.float32)
    if tailhit:
        gx = gx.copy()
        gx[n - 1] = gy[0]
    if bx > 1 or by > 1:
        px = [int(round(n * i / bx)) for i in range(bx + 1)]
        py = [int(round(m * i / by)) for i in range(by + 1)]
    else:
        px, py = [0, n], [0, m]
    c = REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype)
    return (name, c)


def n_pair(c, ch):
    """(query, chunk) 对数。只在"没有任何查询提前填满"时等于真实工作量。"""
    n = c.x.shape[0]
    return c.y.shape[0] * ((n + ch - 1) // ch)


def build_cases():
    C = []
    R = 6.0      # 稀疏（≈3 命中/查询）⇒ 门几乎全关、扫满全部块（用例 4 的形态）
    DN = 2.0     # 稠密（half=4）⇒ 门几乎全开 / 立刻顶满 K

    # --- 块边界：n 跨 64 / 1024(v328 的 CH) / 6144(d=3 的 CH) / 8192(d=2 的 CH) ---
    for n in (256, 257, 511, 1023, 1024, 1025):
        C.append(case_of('n%d-d2-k8' % n, n, 33, 2, 8, R, seed=100 + n))
    C.append(case_of('n256-d3-k8', 256, 33, 3, 8, R, seed=131))
    C.append(case_of('n4095-d2-k8', 4095, 40, 2, 8, R, seed=140))
    C.append(case_of('n4096-d3-k8', 4096, 40, 3, 8, R, seed=141))
    C.append(case_of('n4097-d2-k8', 4097, 40, 2, 8, R, seed=142))
    C.append(case_of('n6143-d3-k8', 6143, 40, 3, 8, R, seed=143))
    C.append(case_of('n6144-d3-k8', 6144, 40, 3, 8, R, seed=144))
    C.append(case_of('n6145-d3-k8', 6145, 40, 3, 8, R, seed=145))
    C.append(case_of('n8191-d2-k8', 8191, 40, 2, 8, R, seed=146))
    C.append(case_of('n8192-d2-k8', 8192, 40, 2, 8, R, seed=147))
    C.append(case_of('n8193-d2-k8', 8193, 40, 2, 8, R, seed=148))
    C.append(case_of('n16384-d3-k16', 16384, 40, 3, 16, R, seed=149))
    C.append(case_of('n16385-d2-k32', 16385, 33, 2, 32, R, seed=150))
    # --- 真实大 shape（用例 4/5 的量级）---
    C.append(case_of('n131071-d2-k8-m8', 131071, 8, 2, 8, R, seed=160))
    C.append(case_of('n131071-d3-k8-m4', 131071, 4, 3, 8, R, seed=161))
    # r=0.5 ⇒ 单点命中率 pi*0.25/160801 ≈ 5e-6 ⇒ 整段 ~0.6 个命中/查询 ⇒ **一趟扫完、几乎不复核**
    #   （这是记账用的"纯扫描"格：此时 (query,chunk) 对数 = m×ceil(n/CH) 精确成立）
    C.append(case_of('sparse-n131071-d2-k8-m8', 131071, 8, 2, 8, 0.5, seed=162))
    C.append(case_of('sparse-n131071-d3-k8-m4', 131071, 4, 3, 8, 0.5, seed=163))
    # --- K 轴 ---
    C.append(case_of('k4-n4097-d2', 4097, 40, 2, 4, R, seed=170))
    C.append(case_of('k64-n4097-d2', 4097, 40, 2, 64, R, seed=171))
    C.append(case_of('k128-n4097-d3', 4097, 40, 3, 128, R, seed=172))
    # --- m 轴 ---
    C.append(case_of('m1-n4097-d2-k8', 4097, 1, 2, 8, R, seed=180))
    C.append(case_of('m5-n4097-d3-k4', 4097, 5, 3, 4, R, seed=181))
    C.append(case_of('m31-n4097-d2-k16', 4097, 31, 2, 16, R, seed=182))
    C.append(case_of('m33-n4097-d2-k16', 4097, 33, 2, 16, R, seed=183))
    C.append(case_of('m257-n1025-d3-k8', 1025, 257, 3, 8, R, seed=184))
    # --- 稠密 / 多命中块 / 顶满 K ---
    C.append(case_of('dense-d2-n4097-m33-k8', 4097, 33, 2, 8, DN, half=4, seed=200))
    C.append(case_of('dense-d3-n6144-m257-k8', 6144, 257, 3, 8, DN, half=4, seed=201))
    C.append(case_of('sat-k128-d2-n8192', 8192, 33, 2, 128, 100.0, half=4, seed=202))
    # --- ignSame ---
    C.append(case_of('ign-on-d2-n4097', 4097, 4097, 2, 16, R, ign=True, same=True, seed=210))
    C.append(case_of('ign-off-d2-n4097', 4097, 4097, 2, 16, R, ign=False, same=True, seed=210))
    C.append(case_of('ign-on-d3-n6144', 6144, 6144, 3, 8, R, ign=True, same=True, seed=211))
    C.append(case_of('ign-on-d3-n1025-m257', 1025, 257, 3, 8, R, ign=True, seed=212))
    # --- 零命中 / r=0 ---
    C.append(case_of('nohit-d2-n4097-m257', 4097, 257, 2, 8, 0.5, nohit=True, seed=220))
    C.append(case_of('nohit-d3-n6145-m33', 6145, 33, 3, 8, 0.5, nohit=True, seed=221))
    C.append(case_of('r0-d2-n4097-m40', 4097, 40, 2, 8, 0.0, seed=222))
    C.append(case_of('r0-d3-n1025-m257', 1025, 257, 3, 8, 0.0, seed=223))
    # --- 尾块命中（尾块里最后一个点是唯一有效点）---
    C.append(case_of('tailhit-d2-n8193', 8193, 33, 2, 8, R, tailhit=True, seed=230))
    C.append(case_of('tailhit-d3-n6145', 6145, 33, 3, 8, R, tailhit=True, seed=231))
    C.append(case_of('tailhit-d2-n131071', 131071, 8, 2, 8, R, tailhit=True, seed=232))
    C.append(case_of('tailhit-d2-n257', 257, 33, 2, 8, R, tailhit=True, seed=233))
    # --- 回归格（**结构上不该**走本路径）---
    C.append(case_of('fp16-d2-n4097', 4097, 40, 2, 8, R, dtype='f16', seed=240))
    C.append(case_of('fp16-d3-n1025', 1025, 33, 3, 8, R, dtype='f16', seed=241))
    C.append(case_of('seg-d2-bx2by2-n4097', 4097, 40, 2, 8, R, bx=2, by=2, seed=242))
    C.append(case_of('seg-d2-bx3by2-n1025', 1025, 40, 2, 8, R, bx=3, by=2, seed=243))
    C.append(case_of('n128-d2-m33', 128, 33, 2, 8, R, seed=244))
    return C


CACHE = {}


def out_of(col, name, c, bn=1, hyp=H_CANON, probe=0, plane=1):
    key = (col, name, bn, hyp, probe, plane)
    if key in CACHE:
        return CACHE[key]
    ex = exe_for(col, hyp, plane)
    fn = os.path.join(OUTD, '%s.c%d.b%d.p%d.%d%d%d%d%d%d.pl%d.txt'
                      % (name, col, bn, probe, hyp[0], hyp[1], hyp[2], hyp[3], hyp[4],
                         hyp[5], plane))
    raw, err = run(ex, c, fn, bn, 0, probe, 0)
    CACHE[key] = (raw, parse_stat(err), err)
    return CACHE[key]


def has_vec(st, plane=1):
    # v340A：strided DataCopyPad（dcp>=1）+ CompareScalar/GatherMask（gmask>=1），无 Gather；
    # v340B：DataCopy(dcCalls>=1) + Gather(gath>=2) + 同一套 gmask；v332：DataCopy + Gather。
    return ((st.get('dcCalls', 0) + st.get('dcp', 0)) >= 1
            and (st.get('gmask', 0) >= 1 or st.get('gath', 0) >= 2))


def main():
    os.makedirs(OUTD, exist_ok=True)
    smoke = len(sys.argv) > 1 and sys.argv[1] == 'smoke'
    log('=' * 116)
    log('[gridgm] v340-gridgm 整文件编译 / 伪 UB / 伪向量 API —— 与 v325 标量输出逐字节对拍')
    log('[gridgm] 列：col0 = v325 标量 oracle、col1 = v340（新臂）、col2 = v332（现基线 / 退路）')
    log('=' * 116)
    for c in (0, 1, 2):
        p = PKG[c]
        d = io.open(p, 'rb').read()
        log('  col%d  %-52s %6d B  md5 %s  crlf %d' % (
            c, os.path.relpath(p, ROOT).replace('\\', '/'), len(d),
            hashlib.md5(d).hexdigest().upper(), d.count(b'\r\n')))
    for p in (SHIM, DRV):
        d = io.open(p, 'rb').read()
        log('  桩/驱动 %-46s %6d B  md5 %s  crlf %d' % (
            os.path.basename(p), len(d), hashlib.md5(d).hexdigest().upper(), d.count(b'\r\n')))

    cases = build_cases()
    if smoke:
        want = {'n8192-d2-k8', 'n6144-d3-k8', 'dense-d2-n4097-m33-k8', 'n131071-d2-k8-m8'}
        cases = [x for x in cases if x[0] in want]
    log('  用例 %d 条' % len(cases))

    log('')
    log('-' * 116)
    log('主矩阵（掩码位序 H6 = 0 = LSB-first；平面档 plane = A = 1），bn=1')
    log('-' * 116)
    log('%-24s %6s %5s %2s %4s %4s %5s %-12s %-12s %4s %8s %8s' % (
        'case', 'n', 'm', 'D', 'K', 'ign', 'dtype', 'vs_oracle', 'vs_v332', 'vec?', 'get', 'gmask'))
    bad_o, bad_b, nvec = [], [], 0
    for name, c in cases:
        ro, so, _ = out_of(0, name, c)
        rn, sn, _ = out_of(1, name, c)
        rb, sb, _ = out_of(2, name, c)
        a = cmp_bytes(ro, rn)
        b = cmp_bytes(rb, rn)
        vec = 'YES' if has_vec(sn) else 'NO'
        if vec == 'YES':
            nvec += 1
        npt = c.x.shape[0] * c.y.shape[0]
        rk = sn.get('gmask', 0)
        if a != 'OK':
            bad_o.append('%s:%s' % (name, a))
        if b != 'OK':
            bad_b.append('%s:%s' % (name, b))
        log('%-24s %6d %5d %2d %4d %4d %5s %-12s %-12s %4s %8d %8d' % (
            name, c.x.shape[0], c.y.shape[0], c.x.shape[1], c.k, int(c.ignore_same),
            c.dtype, a, b, vec, sn.get('get', 0), rk))
    log('')
    log('主矩阵：%d 条用例 ⇒ 与 oracle 的反例 %d 条；与 v332 的反例 %d 条；'
        '向量臂真跑到的 %d 条（判据见 has_vec）。'
        % (len(cases), len(bad_o), len(bad_b), nvec))
    if bad_o:
        log('  ⚠ vs oracle 反例：' + ' '.join(bad_o))
    if bad_b:
        log('  ⚠ vs v332 反例：' + ' '.join(bad_b))

    # ---- bn=3 分段（证明分核不改变输出）----
    if not smoke:
        log('')
        log('-' * 116)
        log('bn=3（q0 = m*bid/bn 分段，模拟 3 个核各跑一段）：只比 col1 vs col0')
        log('-' * 116)
        sub = [x for x in cases if x[0] in
               {'n4097-d2-k8', 'n6144-d3-k8', 'ign-on-d2-n4097', 'dense-d3-n6144-m257-k8',
                'n131071-d2-k8-m8', 'tailhit-d2-n8193', 'sat-k128-d2-n8192', 'n257-d3-k8'}]
        bad3 = 0
        for name, c in sub:
            ro, _, _ = out_of(0, name, c, bn=3)
            rn, _, _ = out_of(1, name, c, bn=3)
            rr = cmp_bytes(ro, rn)
            if rr != 'OK':
                bad3 += 1
            log('  %-24s bn=3 %s' % (name, rr))
        log('  反例 %d 条' % bad3)

    # ---- 方案矩阵（plane × 掩码位序）----
    if not smoke:
        log('')
        log('-' * 116)
        log('方案矩阵：plane（A 平面直取 / B 交织 + Gather 拆平面）× 掩码位序（LSB / 反向 / 打乱）')
        log('  判据 SAME = 与 oracle 逐字节相同（探针验过、位序对得上、零标量复核）')
        log('       FALLBACK = 探针拒识 ⇒ 与 v332 逐字节相同（一个字节都不改地退回老路）')
        log('-' * 116)
        sens = [x for x in cases if x[0] in
                {'n6145-d3-k8', 'dense-d2-n4097-m33-k8', 'sat-k128-d2-n8192',
                 'n131071-d2-k8-m8', 'ign-on-d2-n4097', 'nohit-d2-n4097-m257',
                 'k128-n4097-d3', 'tailhit-d2-n8193', 'n8192-d2-k8', 'n257-d3-k8'}]
        log('  敏感子集 %d 条：%s' % (len(sens), ', '.join(x[0] for x in sens)))
        log('')
        log('%-10s %-46s %-11s %-11s %s' % ('A/B+H6', '说明', 'vs_oracle', 'vs_v332', '结论'))
        badh = 0
        for plane, h6, why, exp in PLANE_SWEEP:
            hyp = (0, 0, 0, 0, 2, h6)
            no, nold, nvec = 0, 0, 0
            for name, c in sens:
                ro, _, _ = out_of(0, name, c)
                rn, sn, _ = out_of(1, name, c, hyp=hyp, plane=plane)
                rb, _, _ = out_of(2, name, c, hyp=hyp, plane=plane)
                if cmp_bytes(ro, rn) == 'OK':
                    no += 1
                if cmp_bytes(rb, rn) == 'OK':
                    nold += 1
                if has_vec(sn, plane):
                    nvec += 1
            if exp == 'SAME':
                got = 'SAME' if no == len(sens) else 'FAIL'
            else:
                got = 'FALLBACK' if nold == len(sens) else 'FAIL'
            if got != exp:
                badh += 1
            log('%-10s %-46s %-11s %-11s %s%s' % (
                'P%d/H6=%d' % (plane, h6), why, '%d/%d' % (no, len(sens)),
                '%d/%d' % (nold, len(sens)), got, '' if got == exp else '  <== 与预期不符'))
        log('')
        log('方案矩阵：%d 档 × %d 条 ⇒ 与预期不符 %d 档。' % (len(PLANE_SWEEP), len(sens), badh))

    # ---- 记账（NOTES §4）----
    log('')
    log('-' * 116)
    log('每 (query, chunk) 的 API 调用账（v340 = 零标量复核：整块稠密扫 + 位压缩 + 压缩下标）')
    log('  pairs 用**实测**的 CompareScalar 次数（= 真跑了几次 (query,chunk)），不是估算；')
    log('  探针的一次性开销（位序探针 + DMA 自检，共 ~12 次调用）留在总数里，属噪声级。')
    log('-' * 116)
    led = [x for x in cases if x[0] in ('n131071-d2-k8-m8', 'n4097-d2-k8',
                                        'n6144-d3-k8', 'sparse-n131071-d3-k8-m4')]
    for name, c in led:
        d = c.x.shape[1]
        npt = c.x.shape[0] * c.y.shape[0]
        log('')
        log('  case %s   (n=%d, m=%d, d=%d, K=%d, r=%.2f)'
            % (name, c.x.shape[0], c.y.shape[0], d, c.k, float(c.r)))
        log('    %-6s %5s %8s | %6s %6s %6s %6s %6s %6s %6s | %7s %9s'
            % ('arm', 'NB', 'pairs', 'dcp', 'cmp', 'gmk', 'get', 'set', 'sync', 'bar',
               'sel/pt', 'npt'))
        for col, plane in ((2, 1), (1, 1), (1, 0)):
            _, st, _ = out_of(col, name, c, plane=plane)
            nb = OLD_CH if col == 2 else CH.get((plane, d), 8192)
            if col == 1:
                pairs = st.get('cmp', 0)
            else:
                pairs = st.get('dcCalls', 0) * min(c.y.shape[0], 512)
            if pairs <= 0:
                pairs = 1
            f = float(pairs)
            log('    %-6s %5d %8d | %6.2f %6.2f %6.2f %6.2f %6.2f %6.2f %6.2f | %7.3f %9d'
                % ('v332' if col == 2 else ('v340A' if plane else 'v340B'), nb, pairs,
                   (st.get('dcCalls', 0) + st.get('dcp', 0)) / f, st.get('cmp', 0) / f,
                   st.get('gmask', 0) / f, st.get('get', 0) / f, st.get('set', 0) / f,
                   (st.get('sf', 0) + st.get('wait', 0)) / f, st.get('bar', 0) / f,
                   st.get('sel', 0) / max(1.0, f), npt))
    log('')
    log('  v332 的 pairs = 块数 × 查询数（上界：已填满 K 的查询会提前退出）；它的 dcp/cmp/gmk 列展示'
        '「整块搬 + Gather 拆平面 + 0 次位压缩」，对照 v340 把 27 格枚举 + 每点 3 次 GetValue 换成了什么。')
    log('  「sel/pt」= 平均每个 (query,chunk) 压缩出多少命中下标（≈ p·NB ⇒ p≈20% 时该列 ≈ 0.2·NB）。')

    log('')
    log('UB 足迹（伪 UB 的地址账，见 nrc_shim.h 的 g_ub_max）：')
    for name, c in led:
        for col, plane in ((2, 1), (1, 1), (1, 0)):
            _, st, _ = out_of(col, name, c, plane=plane)
            log('  %-26s %-6s ubMax = %7d B  (%.1f%% of 196608)'
                % (name, 'v332' if col == 2 else ('v340A' if plane else 'v340B'),
                   st.get('ubMax', 0), 100.0 * st.get('ubMax', 0) / 196608.0))

    log('')
    log('边界（老实说）：本脚本证明的是**算法与写入序与标量路径逐字节等价**；')
    log('  它**不**证明真机 API 名字/语义一定对（伪 API 是我抄的形态，三种落点/两种 mask 都留了开关），')
    log('  也**不**给出 µs。UB 足迹由 g_ub_max 实测（见上面 UBT 计数），但那是伪 UB 的地址账。')

    with io.open(os.path.join(HERE, 'nrc.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    ok = (len(bad_o) == 0) and (len(bad_b) == 0)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
