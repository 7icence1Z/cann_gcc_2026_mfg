# -*- coding: utf-8 -*-
# =====================================================================
# [segtile] v334-segtile 的整文件编译 + 伪 UB + 伪向量 API 逐字节对拍
#
# 为什么需要它：tools/radius_hostsim.py 只抽 [CORE-BEGIN]..[CORE-END] 里的标量代码，
#   向量段虽然在 CORE 段**内**，hostsim 的 TU 却**不定义** RADIUS_HAVE_VEC
#   ⇒ 本地模拟器永远看不到向量路径。本脚本把整份 core 原样拼进 TU 并**定义**该宏，
#   用 build/research/2dtile/shim2dt.h（伪 UB + 伪向量 API，本目录只读取不修改）真跑向量路径。
#
# 四列：
#   col 0 = ops/radius/v325-multiplex      （基线：逐查询标量扫描）⇒ 语义 oracle
#   col 1 = ops/radius/v334-segtile        （本包）⇒ seg 且 !probe 且 bhead 时走二维分块路径
#   col 2 = ops/radius/v328-vecgate-fp16   （第 140 炮，8/8 Pass 的 !seg 向量门控）⇒ 只用于
#           `!seg` 回归：证明本发没有扰动既有路径
# 判据：col1 的输出与 col0 **逐 token 全等**（输出是 int64，逐 token = 逐字节）。
#
# 两条自我防护（AGENTS §8.5）：
#   ① 每个 seg 用例打印 col1 的 `dc`（GM->UB 元素数）与 `set`（UB 标量写次数）。
#      dc = 0 说明向量分支根本没跑，那种"逐字节相同"是零证据；
#      v334 进分块路径必先造 1024 项字节偏移表（1024 次 SetValue）⇒ set >= 1024 是本包的判据。
#   ② 每个用例打印 oracle 的命中槽数（row1 != -1 的个数）：0 命中的用例对"点序"零信息。
#
# 覆盖（NOTES §6 的表就是本脚本打出来的）：详见下方 cases 段的分组注释。
#
# 用法：python -B build/research/segtile/ab_seg.py
#   日志写到 build/research/segtile/ab_seg.log（UTF-8+LF）
#   退出码 0 = 主矩阵与负控全部逐字节相同且零反例。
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
    1: os.path.join(ROOT, 'ops', 'radius', 'v334-segtile', 'op_kernel', 'radius.cpp'),
    2: os.path.join(ROOT, 'ops', 'radius', 'v328-vecgate-fp16', 'op_kernel', 'radius.cpp'),
}
VECCOL = {0: False, 1: True, 2: True}
SHIM = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
DRV = os.path.join(ROOT, 'build', 'research', '2dtile', 'drv.cpp')
OUTD = os.path.join(HERE, '_out')
CASE = os.path.join(HERE, '_case.txt')
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


def compose(col, flush=0):
    with io.open(SHIM, 'r', encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, 'r', encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = SIM.extract_core(PKG[col])
    tag = 'c%d_f%d' % (col, flush)
    parts = [
        '// 自动生成，勿手改（build/research/segtile/ab_seg.py）  %s' % tag,
        SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        '#ifndef FPGATE_FLUSH', '#define FPGATE_FLUSH %d' % flush, '#endif',
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if VECCOL[col] else '// 基线列：不定义 RADIUS_HAVE_VEC',
        core, drv,
    ]
    tu = os.path.join(HERE, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(HERE, '_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


EXE = {}


def exe_for(col, flush=0):
    key = (col, flush)
    if key not in EXE:
        EXE[key] = compose(col, flush)
    return EXE[key]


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
        for pre in ('STAT ', 'GATE '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    k, v = it.split('=')
                    d[k] = int(v)
    return d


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


def bytes_of(raw):
    return toks(raw) if raw is not None else []


def row1_of(raw, e, qi, k):
    t = toks(raw)
    b = 1 + e + qi * k
    return ' '.join(x.decode() for x in t[b:b + k])


def count_hits(raw):
    """oracle 输出里 row1 != -1 的槽数 = 真命中槽数（0 ⇒ 这条用例对点序零信息）。"""
    if raw is None:
        return -1
    t = toks(raw)
    e = int(t[0])
    row1 = t[1 + e:1 + 2 * e]
    return sum(1 for x in row1 if x != b'-1')


def cloud(rng, m, d, half=400, step=0.5):
    return (rng.integers(-half, half + 1, size=(m, d)) * step).astype(np.float32)


def split(n, b):
    return [int(round(n * i / b)) for i in range(b + 1)]


def mk(name, gx, gy, r, k, px, py, ign=False, dtype='f32'):
    c = REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype)
    return (name, c)


R = 6.0   # 稀疏命中（≈3 命中/查询）⇒ 门几乎全关、扫满全部 x 块


def gen(seed):
    rng = np.random.default_rng(seed)
    out = []
    A = out.append

    # ---------------- 组 1：基础形状（bx/by 各种相对大小 + 块边界） ----------------
    for (nm, n, m, d, k, bx, by) in [
            ('bx2by2-n4097-m40-d2', 4097, 40, 2, 8, 2, 2),
            ('bx3by2-n1025-m40-d2', 1025, 40, 2, 8, 3, 2),
            ('bx2by3-n1025-m60-d2', 1025, 60, 2, 8, 2, 3),   # bx < by ⇒ 越界查询钳末批
            ('bx4by2-n2049-m40-d2', 2049, 40, 2, 8, 4, 2),   # bx > by
            ('bx2by1-n1025-m40-d2', 1025, 40, 2, 8, 2, 1),   # by=1、bx=2 ⇒ seg 仍真
            ('bx2by2-n4096-m40-d3', 4096, 40, 3, 8, 2, 2),
            ('bx3by3-n8192-m257-d3', 8192, 257, 3, 8, 3, 3),
            ('bx1by2-n1025-m60-d2', 1025, 60, 2, 8, 1, 2),   # bx=1 & by=2 ⇒ seg 真、窗 = 全数组
            ('bx2by2-n1023-m33-d2', 1023, 33, 2, 8, 2, 2),   # n 不足一块
            ('bx2by2-n1025-m33-d3', 1025, 33, 3, 8, 2, 2),   # n 跨块边界
            ('bx4by4-n16385-m40-d2', 16385, 40, 2, 8, 4, 4),  # 多块长扫
            ('bx3by2-n4500-m300-d3', 4500, 300, 3, 32, 3, 2),
    ]:
        # d=3 的点云在 401^3 格点上几乎撞不到 r=6 的球 ⇒ d=3 用 half=40（81^3 格点）
        hw = 40 if d == 3 else 400
        gx = cloud(rng, n, d, half=hw)
        gy = cloud(rng, m, d, half=hw)
        A(mk(nm, gx, gy, R, k, split(n, bx), split(m, by), dtype='f32'))

    # ---------------- 组 2：空批 / 重复端点（px、py 有相邻相等） ----------------
    gx = cloud(rng, 2048, 2)
    gy = cloud(rng, 40, 2)
    A(mk('emptyXb-bx4-n2048', gx, gy, R, 8, [0, 1024, 1024, 1536, 2048], split(40, 2)))
    A(mk('emptyXb-all-bx2-n2048', gx, gy, R, 8, [0, 0, 2048], split(40, 2)))
    A(mk('emptyYb-by4-m40', gx, gy, R, 8, split(2048, 2), [0, 10, 10, 30, 40]))
    A(mk('emptyYb-tail-by3-m40', gx, gy, R, 8, split(2048, 2), [0, 20, 35, 40]))

    # ---------------- 组 3：ignSame / 空命中 / 顶满 K / r=0 ----------------
    gx = cloud(rng, 2048, 2)
    A(mk('ign-on-bx2by2-n2048', gx, gx.copy(), R, 16, split(2048, 2), split(2048, 2), ign=True))
    A(mk('ign-off-bx2by2-n2048', gx, gx.copy(), R, 16, split(2048, 2), split(2048, 2), ign=False))
    gy = (cloud(rng, 60, 2) + np.float32(1000.0)).astype(np.float32)
    A(mk('nohit-bx2by2-n2048', gx, gy, 0.5, 8, split(2048, 2), split(60, 2)))
    gd = cloud(rng, 2048, 2, half=4)
    A(mk('fullK-bx2by2-n2048', gd, gd.copy(), 100.0, 8, split(2048, 2), split(2048, 2), ign=True))
    A(mk('r0-bx2by2-n2048', gx, gy, 0.0, 8, split(2048, 2), split(60, 2)))

    # ---------------- 组 4：精确贴边 d2 == r2（`<=` 判据的生死点） ----------------
    #   x 前 5 点相对 y 的偏移 (3,4)/(0,5)/(4,3)/(1,1)/(5,1) ⇒ d2 = 25/25/25/2/26，r = 5 ⇒ r2 = 25
    #   （全整数、全 fp32 精确）⇒ 前 3 个是**恰好贴边必须命中**，第 5 个恰好不命中。
    n, m = 512, 40
    gx = cloud(rng, n, 2) + np.float32(300.0)          # 其余点全部远离
    gy = np.zeros((m, 2), dtype=np.float32)
    gy[:, 0] = np.arange(m, dtype=np.float32) * 0.5
    for j, (dx, dy) in enumerate([(3, 4), (0, 5), (4, 3), (1, 1), (5, 1)]):
        gx[j] = gy[0] + np.array([dx, dy], dtype=np.float32)
    A(mk('tie-d2-bx2by2-n512', gx, gy, 5.0, 8, [0, 256, 512], split(m, 2)))

    # ---------------- 组 4b：**点序序列**的拳头用例（人可逐槽核对） ----------------
    #   x 是间隔 1 的共线点列 x[t] = (t, 0)，y[i] = (i, 0)，r = 1.5 ⇒ 每个查询的真命中**恰好**
    #   是 {i-1, i, i+1}（边界 i=0 只有 {0,1}）。bhead=1 时扫描序 = 段0(本批窗) ++ 段1(全数组)
    #   ⇒ 期望槽位（K 够大时）= [窗内命中升序] ++ [全数组命中升序]，**同一批点会被写两遍**。
    #   K=8 > 3+3 ⇒ 整条序列全落盘 ⇒ 逐字节相等 = **序列与重数逐槽相等**（不只是前 K 个）。
    #   K=4 < 3+3 ⇒ 在**段1 中途**截断 ⇒ 逐字节相等 = 停点也相同。
    n, m = 1024, 64
    lx = np.zeros((n, 2), dtype=np.float32)
    lx[:, 0] = np.arange(n, dtype=np.float32)
    ly = np.zeros((m, 2), dtype=np.float32)
    ly[:, 0] = np.arange(m, dtype=np.float32)
    A(mk('chain-d2-bx2by2-K8', lx, ly, 1.5, 8, [0, 512, 1024], split(m, 2)))
    A(mk('chain-d2-bx2by2-K4', lx, ly, 1.5, 4, [0, 512, 1024], split(m, 2)))
    A(mk('chain-d2-bx3by2-K12', lx, ly, 1.5, 12, [0, 300, 512, 1024], split(m, 2)))
    A(mk('chain-d2-ign-on-K8', lx, ly, 1.5, 8, [0, 512, 1024], split(m, 2), ign=True))
    lx3 = np.zeros((n, 3), dtype=np.float32)
    lx3[:, 0] = np.arange(n, dtype=np.float32)
    lx3[:, 1] = np.arange(n, dtype=np.float32) % 2
    ly3 = np.zeros((m, 3), dtype=np.float32)
    ly3[:, 0] = np.arange(m, dtype=np.float32)
    A(mk('chain-d3-bx2by2-K8', lx3, ly3, 1.5, 8, [0, 512, 1024], split(m, 2)))

    # ---------------- 组 5：fp16（含次正规 / 大幅值）+ 块边界 ----------------
    for (nm, n, m, d, k, bx, by) in [
            ('fp16-d3-bx2by2-n4096-m40', 4096, 40, 3, 8, 2, 2),
            ('fp16-d2-bx2by2-n4096-m40', 4096, 40, 2, 8, 2, 2),
            ('fp16-d3-bx3by2-n1025-m33', 1025, 33, 3, 8, 3, 2),
            ('fp16-d2-bx2by2-n1025-m257-k32', 1025, 257, 2, 32, 2, 2),
            ('fp16-d2-bx4by2-n16385-m40', 16385, 40, 2, 8, 4, 2),
    ]:
        hw = 40 if d == 3 else 400
        gx = cloud(rng, n, d, half=hw)
        gy = cloud(rng, m, d, half=hw)
        A(mk(nm, gx, gy, R, k, split(n, bx), split(m, by), dtype='f16'))
    # 次正规：half 的最小正规数是 2^-14 = 6.1e-5 ⇒ 用 2^-20 的整数倍（= 16·2^-24，half 的
    #   最小步长是 2^-24 ⇒ 这些值在 half 里**精确可表示**，dump_case 不会拒绝）
    n, m = 1024, 33
    gx = (rng.integers(-8, 9, size=(n, 2)) * np.float32(2.0 ** -20)).astype(np.float32)
    gy = (rng.integers(-2, 3, size=(m, 2)) * np.float32(2.0 ** -20)).astype(np.float32)
    A(mk('fp16-subnormal-bx2by2-n1024', gx, gy, 1.0e-7, 8, split(n, 2), split(m, 2), dtype='f16'))
    # 大幅值：half 最大 ~65504
    gx = (rng.integers(-1, 2, size=(n, 2)) * np.float32(60000.0)).astype(np.float32)
    gy = (rng.integers(-1, 2, size=(m, 2)) * np.float32(20000.0)).astype(np.float32)
    A(mk('fp16-bigmag-bx2by2-n1024', gx, gy, 1.0e30, 8, split(n, 2), split(m, 2), dtype='f16'))

    # ---------------- 组 6：查询条数跨 VEC_QB=16 的分组边界 ----------------
    for m2 in (5, 16, 17, 33, 257):
        gx = cloud(rng, 2048, 2)
        gy = cloud(rng, m2, 2)
        A(mk('m%d-bx2by2-n2048' % m2, gx, gy, R, 8, split(2048, 2), split(m2, 2)))

    # ---------------- 组 7：!seg 回归（不该进新分支；col1 必须与 col2 逐字节同） ----------------
    for (nm, n, m, d, k, dtype, ign, same) in [
            ('nseg-f32-n4097-m40', 4097, 40, 2, 8, 'f32', False, False),
            ('nseg-f32-n1025-m33-d3', 1025, 33, 3, 8, 'f32', False, False),
            ('nseg-f16-n4096-m40-d3', 4096, 40, 3, 8, 'f16', False, False),
            ('nseg-f16-n1024-m33-d2', 1024, 33, 2, 4, 'f16', False, False),
            ('nseg-f32-ign-n2048', 2048, 2048, 2, 16, 'f32', True, True),
            ('nseg-small-n128-m33', 128, 33, 2, 8, 'f32', False, False),
    ]:
        hw = 40 if d == 3 else 400
        gx = cloud(rng, n, d, half=hw)
        gy = gx.copy() if same else cloud(rng, m, d, half=hw)
        A(mk(nm, gx, gy, R, k, [0, n], [0, m], ign=ign, dtype=dtype))

    return out


def main():
    os.makedirs(OUTD, exist_ok=True)
    log('=' * 118)
    log('[segtile] v334-segtile 整文件编译 / 伪 UB / 伪向量 API —— 与 v325 标量输出逐字节对拍')
    log('=' * 118)
    for c in (0, 1, 2):
        p = PKG[c]
        d = io.open(p, 'rb').read()
        log('  col%d  %-52s %6d B  md5 %s  crlf %d' % (
            c, os.path.relpath(p, ROOT).replace('\\', '/'), len(d),
            hashlib.md5(d).hexdigest().upper(), d.count(b'\r\n')))
    log('  shim2dt.h md5 %s  crlf %d' % (
        hashlib.md5(io.open(SHIM, 'rb').read()).hexdigest().upper(),
        io.open(SHIM, 'rb').read().count(b'\r\n')))
    log('  drv.cpp   md5 %s' % hashlib.md5(io.open(DRV, 'rb').read()).hexdigest().upper())

    cases = gen(20261120)
    ex_b = exe_for(0, 0)
    ex_n = exe_for(1, 0)
    ex_h = exe_for(1, 1)     # fp16 Cast 次正规冲零的**最坏猜想**（门的最小裕度检验）
    ex_r = exe_for(2, 0)

    log('')
    log('-' * 118)
    log('主矩阵：probe=0 / bhead=1（= 第 132 炮门控命中的那 6 格：用例 2-7）；bn=1 与 bn=3 各跑一遍')
    log('-' * 118)
    log('%-34s %6s %5s %2s %4s %5s %6s %-12s %-12s %5s %8s %8s %8s %8s' % (
        'case', 'n', 'm', 'D', 'K', 'dtype', 'hits', 'bn=1', 'bn=3', 'vec?',
        'dc(v325)', 'dc(v334)', 'get', 'put'))
    bad_total = 0
    stats = {}
    base_stats = {}
    nvec = 0
    nhits0 = 0
    for name, c in cases:
        is_seg = (len(c.ptr_x) > 2) or (len(c.ptr_y) > 2)
        r1 = '-'
        for bn in ((1, 3) if is_seg else (1,)):
            rb, eb = run(ex_b, c, os.path.join(OUTD, '%s.b%d.base.txt' % (name, bn)), bn,
                         qblk=0, probe=0, bhead=(1 if is_seg else 0))
            rn, en = run(ex_n, c, os.path.join(OUTD, '%s.b%d.new.txt' % (name, bn)), bn,
                         qblk=0, probe=0, bhead=(1 if is_seg else 0))
            rr = cmp_bytes(rb, rn)
            if bn == 1:
                r1 = rr
                stats[name] = parse_stat(en)
                base_stats[name] = parse_stat(eb)
                hits = count_hits(rb)
                if name.startswith('chain-'):
                    e = c.y.shape[0] * c.k
                    log('  [序列核对] %-24s 查询 5  row1：v325 = %s' % (name, row1_of(rb, e, 5, c.k)))
                    log('  [序列核对] %-24s 查询 5  row1：v334 = %s' % (name, row1_of(rn, e, 5, c.k)))
            else:
                if rr != 'OK':
                    r1 = '%s(bn3)' % rr
            if rn is None or rb is None:
                bad_total += 1
        st = stats[name]
        bs = base_stats[name]
        vec = 'YES' if st.get('set', 0) >= 1024 else 'NO'
        if vec == 'YES':
            nvec += 1
        if hits > 0:
            nhits0 += 1
        if r1 != 'OK':
            bad_total += 1
        log('%-34s %6d %5d %2d %4d %5s %6d %-12s %-12s %5s %8d %8d %8d %8d' % (
            name, c.x.shape[0], c.y.shape[0], c.x.shape[1], c.k, c.dtype,
            hits, r1, '-', vec, bs.get('dc', 0), st.get('dc', 0),
            st.get('get', 0), st.get('put', 0)))
    log('')
    log('主矩阵：%d 条用例 ⇒ 反例 %d 条；向量分支真跑到（set>=1024）的 %d 条；'
        '命中槽数 > 0 的 %d 条' % (len(cases), bad_total, nvec, nhits0))

    # ---- !seg 回归：col1 vs col2（v328）逐字节 ----
    log('')
    log('-' * 118)
    log('!seg 回归：col1(v334) vs col2(v328) —— 本发不该扰动既有路径')
    log('-' * 118)
    bad_reg = 0
    for name, c in cases:
        if len(c.ptr_x) > 2 or len(c.ptr_y) > 2:
            continue
        for bn in (1, 3):
            r2v, e2 = run(ex_r, c, os.path.join(OUTD, '%s.b%d.v328.txt' % (name, bn)), bn)
            r1v, e1 = run(ex_n, c, os.path.join(OUTD, '%s.b%d.new.txt' % (name, bn)), bn)
            rr = cmp_bytes(r2v, r1v)
            if rr != 'OK':
                bad_reg += 1
                log('  %-34s bn=%d  %s' % (name, bn, rr))
        log('  %-34s 相同；dc(v334)=%d dc(v328)=%d vec=%s' % (
            name, parse_stat(e1).get('dc', 0), parse_stat(e2).get('dc', 0),
            'YES' if parse_stat(e1).get('set', 0) >= 1024 else 'NO'))
    log('!seg 回归反例 %d 条' % bad_reg)

    # ---- 负控：seg 用例但 probe=1 或 bhead=0 ⇒ 本包的 dispatch 必须不成立 ----
    log('')
    log('-' * 118)
    log('负控：seg 用例 × {probe=1, bhead=0} ⇒ 必须**不**进分块路径（dc=0 且 set<1024），且逐字节同')
    log('-' * 118)
    log('%-34s %-8s %-12s %5s %5s' % ('case', 'mode', '逐字节', 'dc', 'set'))
    bad_neg = 0
    for name, c in cases:
        if len(c.ptr_x) <= 2 and len(c.ptr_y) <= 2:
            continue
        for (tag, pv, bh) in (('probe=1', 1, 0), ('bhead=0', 0, 0)):
            rb, _ = run(ex_b, c, os.path.join(OUTD, '%s.%s.base.txt' % (name, tag)), 1,
                        qblk=0, probe=pv, bhead=bh)
            rn, en = run(ex_n, c, os.path.join(OUTD, '%s.%s.new.txt' % (name, tag)), 1,
                         qblk=0, probe=pv, bhead=bh)
            st = parse_stat(en)
            ok = cmp_bytes(rb, rn)
            bad = 0
            if ok != 'OK':
                bad += 1
            if st.get('dc', 0) != 0 or st.get('set', 0) >= 1024:
                bad += 1          # dispatch 漏了 ⇒ 负控失败
            bad_neg += bad
            log('%-34s %-8s %-12s %5d %5d' % (name, tag, ok, st.get('dc', 0), st.get('set', 0)))
    log('负控失败 %d 条' % bad_neg)

    # ---- fp16 次正规：Cast 冲零（FPGATE_FLUSH=1）仍必须逐字节同 ----
    log('')
    log('-' * 118)
    log('门的最小裕度检验：FPGATE_FLUSH=1（Cast 把 fp16 次正规数一律冲成 0）下 fp16 用例重跑')
    log('-' * 118)
    log('%-34s %-12s %5s %5s %6s' % ('case', '逐字节', 'dc', 'set', 'vec?'))
    bad_flush = 0
    for name, c in cases:
        if c.dtype != 'f16' or (len(c.ptr_x) <= 2 and len(c.ptr_y) <= 2):
            continue
        rb, _ = run(ex_b, c, os.path.join(OUTD, '%s.f1.base.txt' % name), 1,
                    qblk=0, probe=0, bhead=1)
        rn, en = run(ex_h, c, os.path.join(OUTD, '%s.f1.new.txt' % name), 1,
                     qblk=0, probe=0, bhead=1)
        st = parse_stat(en)
        ok = cmp_bytes(rb, rn)
        if ok != 'OK':
            bad_flush += 1
        log('%-34s %-12s %5d %5d %6s' % (name, ok, st.get('dc', 0), st.get('set', 0),
                                         'YES' if st.get('set', 0) >= 1024 else 'NO'))
    log('FPGATE_FLUSH=1 反例 %d 条' % bad_flush)

    log('')
    log('=' * 118)
    log('汇总：主矩阵反例 %d；负控失败 %d；!seg 回归反例 %d；FPGATE_FLUSH=1 反例 %d'
        % (bad_total, bad_neg, bad_reg, bad_flush))
    log('边界（老实说）：本脚本证明的是**算法与写入序与 v325 标量路径逐字节等价**；')
    log('  它**不**证明伪 API 与真机 API 的名称/语义一致，也**不**给出 µs。')

    with io.open(os.path.join(HERE, 'ab_seg.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if (bad_total == 0 and bad_neg == 0 and bad_reg == 0 and bad_flush == 0) else 1


if __name__ == '__main__':
    sys.exit(main())
