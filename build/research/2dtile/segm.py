# -*- coding: utf-8 -*-
"""v338-seggm 的本地对拍矩阵（seg 臂 GatherMask 路线）。

三列：
  col0 = `v325-multiplex`（**标量 oracle**，没有向量臂 ⇒ 永远是标量路径）
  col1 = `v338-seggm`（本发：seg + fp32 + probe + n>=256 + xbe>xb ⇒ CompareScalar+GatherMask）
  col2 = `v328-vecgate-fp16`（当前真机基线，seg 格仍是纯标量）

所有用例 **probe=1**（真机 host 对多批格就是这么下发：`args_.probe = !(单批∧m·k==2400) && !gate322`；
`probe=0` 会让 seg 格退回 `bhead` 环绕支，本包的路径根本不进 ⇒ AGENTS §8.5）。`bn ∈ {1,3}` 各跑一遍。

用法：
  python -B build/research/2dtile/segm.py            # 主矩阵
  python -B build/research/2dtile/segm.py --msb      # 位序开关（-DSHIM_GMASK_MSB=1）诊断
"""
import hashlib
import io
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ab2dt as A                                        # noqa: E402

ROOT = A.ROOT
PKG = {
    0: os.path.join(ROOT, 'ops', 'radius', 'v325-multiplex', 'op_kernel', 'radius.cpp'),
    1: os.path.join(ROOT, 'ops', 'radius', 'v338-seggm', 'op_kernel', 'radius.cpp'),
    2: os.path.join(ROOT, 'ops', 'radius', 'v328-vecgate-fp16', 'op_kernel', 'radius.cpp'),
}
VECCOL = {0: False, 1: True, 2: True}
OUTD = os.path.join(HERE, '_out338')
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


def compose(col, msb=False):
    shim = io.open(A.SHIM, encoding='utf-8').read()
    drv = io.open(A.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = A.SIM.extract_core(PKG[col])
    fl = ['#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif']
    if msb:
        fl.append('#define SHIM_GMASK_MSB 1')
    tag = 's%d%s' % (col, '_msb' if msb else '')
    parts = [
        '// 自动生成（build/research/2dtile/segm.py） %s' % tag,
        A.SIM.PRELUDE, A.SIM.HELPER, A.SIM.HALF_REF,
        '\n'.join(fl), shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if VECCOL[col] else '// 基线列：不定义 RADIUS_HAVE_VEC',
        core, drv,
    ]
    tu = os.path.join(HERE, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(HERE, '_%s.exe' % tag)
    p = subprocess.run([A.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


def pstat(err):
    """STAT / ST2 / ST3 / GATE 四行全解（ab2dt.parse_stat 不认 ST2/ST3）。"""
    d = {}
    for ln in (err or '').split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 ', 'GATE '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=')
                        try:
                            d[k] = int(v)
                        except ValueError:
                            pass
    return d


def mk(name, gx, gy, r, k, px, py, ign=False, dtype='f32'):
    gx = np.asarray(gx, dtype=np.float32)
    gy = np.asarray(gy, dtype=np.float32)
    return (name, A.REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype))


def c_random(name, n, m, d, k, r, bx=2, by=2, ign=False, dtype='f32', seed=1,
             half=400, nohit=False, same=False, px=None, py=None):
    rng = np.random.default_rng(seed)
    gx = A.cloud(rng, n, d, half)
    gy = gx.copy() if same else A.cloud(rng, m, d, half)
    if nohit:
        gy = (gy + np.float32(1000.0)).astype(np.float32)
    if px is None:
        px = [int(round(n * i / bx)) for i in range(bx + 1)]
    if py is None:
        py = [int(round(m * i / by)) for i in range(by + 1)]
    return mk(name, gx, gy, r, k, px, py, ign, dtype)


def far_cloud(rng, n, d):
    """全部推到 +1000 附近的点云：与未平移的查询点**绝无命中** ⇒ 命中点只能靠手工钉。"""
    return (A.cloud(rng, n, d) + np.float32(1000.0)).astype(np.float32)


def build_cases():
    C = []
    R = 6.0
    # ---------- A. bx/by 形状 16 条 ----------
    C.append(c_random('a01-bx2by2-n1025-d2-k8', 1025, 40, 2, 8, R, bx=2, by=2, seed=1101))
    C.append(c_random('a02-bx2by2-n4097-d3-k8', 4097, 40, 3, 8, R, bx=2, by=2, seed=1102))
    C.append(c_random('a03-bx3by2-n1025-d2-k8', 1025, 40, 2, 8, R, bx=3, by=2, seed=1103))
    C.append(c_random('a04-bx2by3-n1025-d2-k8', 1025, 60, 2, 8, R, bx=2, by=3, seed=1104))
    C.append(c_random('a05-bx4by2-n2049-d3-k8', 2049, 40, 3, 8, R, bx=4, by=2, seed=1105))
    C.append(c_random('a06-bx1by2-n1025-d2-k8', 1025, 40, 2, 8, R, bx=1, by=2, seed=1106))
    C.append(c_random('a07-bx2by1-n1025-d3-k8', 1025, 40, 3, 8, R, bx=2, by=1, seed=1107))
    C.append(c_random('a08-bx5by5-n2050-d2-k8', 2050, 50, 2, 8, R, bx=5, by=5, seed=1108))
    C.append(c_random('a09-bx8by8-n4097-d3-k8', 4097, 64, 3, 8, R, bx=8, by=8, seed=1109))
    C.append(c_random('a10-n1024-chunk-edge', 1024, 40, 2, 8, R, bx=2, by=2, seed=1110))
    C.append(c_random('a11-n1025-chunk-edge', 1025, 40, 3, 8, R, bx=2, by=2, seed=1111))
    C.append(c_random('a12-n1023-chunk-edge', 1023, 40, 2, 8, R, bx=2, by=2, seed=1112))
    C.append(c_random('a13-n256-boundary', 256, 40, 2, 8, R, bx=2, by=2, seed=1113))
    C.append(c_random('a14-n255-fallback', 255, 40, 2, 8, R, bx=2, by=2, seed=1114))
    C.append(c_random('a15-n64-tiny', 64, 40, 2, 8, R, bx=2, by=2, seed=1115))
    C.append(c_random('a16-n16385-d3-multiblock', 16385, 33, 3, 8, R, bx=3, by=3, seed=1116))
    # ---------- B. 命中形态 10 条 ----------
    C.append(c_random('b17-ign-on-d2-n1025', 1025, 1025, 2, 8, R, bx=2, by=2, ign=True, same=True, seed=1201))
    C.append(c_random('b18-ign-off-d2-n1025', 1025, 1025, 2, 8, R, bx=2, by=2, ign=False, same=True, seed=1201))
    C.append(c_random('b19-nohit-d2-n1025', 1025, 40, 2, 8, 0.5, bx=2, by=2, nohit=True, seed=1202))
    C.append(c_random('b20-nohit-d3-n4097', 4097, 40, 3, 8, 0.5, bx=2, by=2, nohit=True, seed=1203))
    C.append(c_random('b21-full-k8-d2-n1025', 1025, 40, 2, 8, 100.0, bx=2, by=2, half=4, seed=1204))
    C.append(c_random('b22-full-k128-d3-n1025', 1025, 40, 3, 128, 100.0, bx=2, by=2, half=4, seed=1205))
    C.append(c_random('b23-r0-d2-n1025', 1025, 40, 2, 8, 0.0, bx=2, by=2, seed=1206))
    C.append(c_random('b24-rtiny-d2-n1025', 1025, 40, 2, 8, 1e-6, bx=2, by=2, nohit=True, seed=1207))
    C.append(c_random('b25-k1-d2-n1025', 1025, 40, 2, 1, R, bx=2, by=2, seed=1208))
    C.append(c_random('b26-k32-d3-n1025', 1025, 40, 3, 32, R, bx=2, by=2, seed=1209))
    # ---------- C. m 规模 / VEC_QT 边界 5 条 ----------
    C.append(c_random('c27-m1-d2-n1025', 1025, 1, 2, 8, R, bx=2, by=2, seed=1301))
    C.append(c_random('c28-m5-d3-n1025', 1025, 5, 3, 8, R, bx=2, by=2, seed=1302))
    C.append(c_random('c29-m256-d2-n1025', 1025, 256, 2, 8, R, bx=2, by=2, seed=1303))
    C.append(c_random('c30-m257-d3-n1025', 1025, 257, 3, 8, R, bx=2, by=2, seed=1304))
    C.append(c_random('c31-m520-d2-n4097', 4097, 520, 2, 8, R, bx=2, by=2, seed=1305))
    # ---------- D. px/py 边界 6 条 ----------
    C.append(c_random('d32-px0pos-d2', 1025, 40, 2, 8, R, px=[3, 517, 1025],
                      py=[0, 20, 40], seed=1401))
    C.append(c_random('d33-px0pos-d3', 2049, 40, 3, 8, R, px=[5, 1000, 2049],
                      py=[0, 20, 40], seed=1402))
    C.append(c_random('d34-emptyx-mid-bx3', 1025, 40, 2, 8, R, px=[0, 340, 340, 1025],
                      py=[0, 20, 40], seed=1403))
    C.append(c_random('d35-emptyx-batch0', 1025, 40, 2, 8, R, px=[0, 0, 1025],
                      py=[0, 20, 40], seed=1404))
    C.append(c_random('d36-emptyy-mid-by3', 1025, 40, 3, 8, R, px=[0, 512, 1025],
                      py=[0, 13, 13, 40], seed=1405))
    C.append(c_random('d37-px-tail-empty', 1025, 40, 2, 8, R, px=[0, 600, 1025, 1025],
                      py=[0, 20, 40], seed=1406))
    # ---------- E. dtype / 数值 5 条（fp16 的 seg 格**不进**本路径 ⇒ 纯回归格） ----------
    C.append(c_random('e38-fp16-seg-d2', 1025, 40, 2, 8, R, bx=2, by=2, dtype='f16', seed=1501))
    C.append(c_random('e39-fp16-seg-d3', 4097, 40, 3, 8, R, bx=2, by=2, dtype='f16', seed=1502))
    rng = np.random.default_rng(1503)
    gx = (A.cloud(rng, 1025, 2) * np.float32(1e15)).astype(np.float32)
    gy = (A.cloud(rng, 40, 2) * np.float32(1e15)).astype(np.float32)
    C.append(mk('e40-bigfp32-d2', gx, gy, 1e29, 8, [0, 517, 1025], [0, 20, 40]))
    rng = np.random.default_rng(1504)
    gx = (A.cloud(rng, 1025, 2) * np.float32(1e-30)).astype(np.float32)
    gy = (A.cloud(rng, 40, 2) * np.float32(1e-30)).astype(np.float32)
    C.append(mk('e41-tinyfp32-d2', gx, gy, 1e-28, 8, [0, 517, 1025], [0, 20, 40]))
    rng = np.random.default_rng(1505)
    gx = (A.cloud(rng, 1025, 2) * np.float32(1e-40)).astype(np.float16)   # 次正规 / 下溢
    gy = (A.cloud(rng, 40, 2) * np.float32(1e-40)).astype(np.float16)
    C.append(mk('e42-fp16-subnormal-d2', gx, gy, 1e-38, 8, [0, 517, 1025], [0, 20, 40], dtype='f16'))

    # ---------- F. 四条对抗用例（NOTES §6.4） ----------
    # ADV1：命中点恰好落在 64 元素边界 / 块边界（63 / 64 / 1023 / 1024）—— 验 256 B 对齐不越界、不串位
    rng = np.random.default_rng(1601)
    gx = far_cloud(rng, 1025, 2)
    gy = A.cloud(rng, 8, 2)
    for q, j in ((0, 63), (1, 64), (2, 1023), (3, 1024)):
        gx[j] = gy[q]
    C.append(mk('F43-ADV1-blk-align', gx, gy, 0.5, 8, [0, 512, 1025], [0, 4, 8]))
    # ADV2：j == i 精确命中（ignSame 开 / 关各一条）—— 验清位
    rng = np.random.default_rng(1602)
    gx = A.cloud(rng, 1025, 2)
    C.append(mk('F44-ADV2-same-idx-ignON', gx, gx[:8].copy(), 0.5, 8, [0, 512, 1025], [0, 4, 8], ign=True))
    C.append(mk('F45-ADV2-same-idx-ignOFF', gx, gx[:8].copy(), 0.5, 8, [0, 512, 1025], [0, 4, 8], ign=False))
    # ADV3：selectCnt 恰好 = K / = K+1 / = 0（三条查询同一次运行）
    rng = np.random.default_rng(1603)
    gx = far_cloud(rng, 1025, 2)
    gy = A.cloud(rng, 8, 2)
    for t in range(8):
        gx[10 + t] = gy[0]                     # q0：恰好 K = 8 个命中
    for t in range(9):
        gx[20 + t] = gy[1]                     # q1：K+1 = 9 个命中 ⇒ 必须截到 8
    gx[40] = gy[2]                             # q2：1 个命中（另配 px 让它落在批外 ⇒ selectCnt 无效）
    C.append(mk('F46-ADV3-selcnt', gx, gy, 0.5, 8, [0, 600, 1025], [0, 4, 8]))
    # ADV4：一个区间**全命中**（掩码全 1）⇒ 上界截断
    gx = np.zeros((1025, 2), dtype=np.float32)
    gy = np.zeros((8, 2), dtype=np.float32)
    C.append(mk('F47-ADV4-allhit', gx, gy, 100.0, 8, [0, 512, 1025], [0, 4, 8]))
    return C


def main():
    msb = '--msb' in sys.argv
    os.makedirs(OUTD, exist_ok=True)
    log('=' * 118)
    log('[v338-seggm] seg 臂 CompareScalar+GatherMask 对拍%s' % ('  【位序开关 MSB-first】' if msb else ''))
    log('=' * 118)
    for c in (0, 1, 2):
        d = io.open(PKG[c], 'rb').read()
        log('  col%d  %-52s %6d B  md5 %s  crlf %d' % (
            c, os.path.relpath(PKG[c], ROOT).replace('\\', '/'), len(d),
            hashlib.md5(d).hexdigest().upper(), d.count(b'\r\n')))
    for p in (A.SHIM, A.DRV):
        d = io.open(p, 'rb').read()
        log('  %-20s %6d B  md5 %s  crlf %d' % (
            os.path.basename(p), len(d), hashlib.md5(d).hexdigest().upper(), d.count(b'\r\n')))
    ex = {c: compose(c, msb=(msb and c == 1)) for c in (0, 1, 2)}

    cases = build_cases()
    log('')
    log('-' * 118)
    log('%-28s %5s %4s %2s %3s %4s %4s %-10s %-10s %-10s %5s %5s' % (
        'case', 'n', 'm', 'D', 'K', 'ign', 'dt', 'col1(bn1)', 'col1(bn3)', 'col2(bn1)', 'cmp', 'gmsk'))
    log('-' * 118)
    bad = 0
    bad2 = 0
    nvec = 0
    stats = {}
    for name, c in cases:
        res = {}
        for bn in (1, 3):
            rb, eb = A.run(ex[0], c, os.path.join(OUTD, '%s.b%d.c0.txt' % (name, bn)), bn, 0, 1, 0)
            rn, en = A.run(ex[1], c, os.path.join(OUTD, '%s.b%d.c1.txt' % (name, bn)), bn, 0, 1, 0)
            ro, eo = A.run(ex[2], c, os.path.join(OUTD, '%s.b%d.c2.txt' % (name, bn)), bn, 0, 1, 0)
            res[bn] = (A.cmp_bytes(rb, rn), A.cmp_bytes(rb, ro), pstat(en), pstat(eo))
        s1, s1b = res[1][0], res[3][0]
        s2 = res[1][1]
        st = res[1][2]
        stats[name] = (st, res[1][3])
        vec = 'Y' if st.get('set', 0) >= 1024 else 'N'
        if vec == 'Y':
            nvec += 1
        if s1 != 'OK' or s1b != 'OK':
            bad += 1
        if s2 != 'OK':
            bad2 += 1
        log('%-28s %5d %4d %2d %3d %4d %4s %-10s %-10s %-10s %5s %5s' % (
            name, c.x.shape[0], c.y.shape[0], c.x.shape[1], c.k, int(c.ignore_same),
            c.dtype, s1, s1b, s2, st.get('cmp', 0), st.get('gmsk', 0)))
    log('')
    log('用例 %d 条 × bn{1,3}；**col1(v338) 反例 %d**；col2(v328 基线) 反例 %d（应为 0：基线是已 Pass 的包）'
        % (len(cases), bad, bad2))
    log('col1 里 `set>=1024` 的（= 真的进了 seg 向量路径）%d 条；其余 n<256 / fp16 / 空 x 批 是**结构上不该进**的回归格'
        % nvec)

    # ---- 工作量台账（v328 标量 vs v338 向量，同一批用例）----
    log('')
    log('-' * 118)
    log('每点工作量台账（桩计数器口径，不是 µs）')
    log('-' * 118)
    log('%-28s %10s %10s | %9s %9s | %9s %9s | %9s %9s' % (
        'case', 'cmp338', 'gmsk338', 'vec328', 'vec338', 'get328', 'get338', 'getGM328', 'getGM338'))
    for name, c in cases:
        st, so = stats[name]
        log('%-28s %10d %10d | %9d %9d | %9d %9d | %9d %9d' % (
            name, st.get('cmp', 0), st.get('gmsk', 0), so.get('vec', 0), st.get('vec', 0),
            so.get('get', 0), st.get('get', 0), so.get('getGM', 0), st.get('getGM', 0)))

    if msb:
        log('')
        log('-' * 118)
        log('位序开关（-DSHIM_GMASK_MSB=1）：桩内写读自洽，只有 kernel 的清位假设错时才会分岔')
        log('-' * 118)
        log('  ignSame=ON 的格必须 DIFF（证明开关能抓住位序错），ignSame=OFF 的格必须 OK（证明开关本身自洽）')
    outp = os.path.join(HERE, '_segm%s.txt' % ('_msb' if msb else ''))
    with io.open(outp, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    log('')
    log('dump -> %s' % outp)


if __name__ == '__main__':
    main()
