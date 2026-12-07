# -*- coding: utf-8 -*-
"""v1710-idrow2 的执行计数测量台：判题 8 格形状 × bn=40/20，逐格数「行向量写」真跑了几次。

做什么（全部是**本地 CPU 语义模拟**，不是真机读数）：
  ① 对每一格造 **均匀浮点云** 的用例（判题口径见 build/cb01/celltab/FIXTURE_RECIPE.md），
     用二分把 r 调到目标命中数 h（h = 每查询命中点数，从用例数组真算，不猜）；
  ② A 列 = 冻结父包 `v1231-idrow`（无 dbg 成员），B 列 = 本包 `v1710-idrow2`（挂计数器）；
     两列**同一个驱动**（build/idrow2/drv2.cpp，o0 顶到 64 B）⇒ 逐字节对拍 = 插桩没改输出；
  ③ 从 B 列 stderr 的 `DBG ...` 行读 20 个计数器，打印每格：走哪条臂 / rowOK / m4 次数。

用法： python -X utf8 -B build\\idrow2\\run.py [只跑某几个 cell 名，逗号分隔]
"""
import importlib.util
import io
import os
import subprocess
import sys
import time

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
DRV2 = os.path.join(HERE, 'drv2.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

OUTD = os.path.join(HERE, '_o')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PKG_REF = os.path.join(ROOT, 'ops', 'radius', 'v1231-idrow', 'op_kernel', 'radius.cpp')
PKG_NEW = os.path.join(ROOT, 'ops', 'radius', 'v1710-idrow2', 'op_kernel', 'radius.cpp')


def compose(kernel, tag, dbg):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV2, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/idrow2/run.py）  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    fl = [ab.GXX, '-O2', '-std=c++17', '-w']
    if dbg:
        fl.append('-DIDROW2_DBG')
    fl += ['-o', exe, tu]
    t0 = time.time()
    p = subprocess.run(fl, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK %-16s %5.1f s' % (tag, time.time() - t0))
    return exe


# ---------------------------------------------------------------- 造用例
def mean_h(x, y, r, sample=64):
    """均匀云下每查询命中点数（float32 逐维累加，与 kernel 的累加次序同）。"""
    m = y.shape[0]
    idx = np.unique(np.linspace(0, m - 1, min(sample, m)).astype(np.int64))
    yy = y[idx]
    d2 = np.zeros((len(idx), x.shape[0]), dtype=np.float32)
    for j in range(x.shape[1]):
        d2 += np.float32(1.0) * (x[None, :, j] - yy[:, None, j]) ** 2
    r2 = np.float32(r) * np.float32(r)
    return float((d2 <= r2).sum(axis=1).mean())


def fit_r(x, y, htarget, lo=1e-4, hi=8.0, iters=26):
    """在 log r 上二分，使 mean_h == htarget（h(r) 单调）。"""
    for _ in range(iters):
        mid = float(np.sqrt(lo * hi))
        h = mean_h(x, y, mid)
        if h < htarget:
            lo = mid
        else:
            hi = mid
    return float(np.sqrt(lo * hi))


def mkcase(name, n, m, d, k, htarget, dtype='f32', ign=False, same=False,
           bx=1, by=1, seed=1, cseed=1):
    rng = np.random.default_rng(seed)
    gx = rng.random((n, d), dtype=np.float32)
    gy = gx.copy() if same else rng.random((m, d), dtype=np.float32)
    if dtype == 'f16':
        # tools/radius_ref.py 的 dump_case 拒绝"写出去会丢精度"的 f16 用例（L1014）
        # ⇒ 先把坐标舍入到 fp16 可精确表示的值，再做二分（否则 h 的标定和落盘数据不一致）
        gx = gx.astype(np.float16).astype(np.float32)
        gy = gy.astype(np.float16).astype(np.float32)
    r = fit_r(gx, gy, htarget)
    if bx > 1 or by > 1:
        px = [int(round(n * i / bx)) for i in range(bx + 1)]
        py = [int(round(m * i / by)) for i in range(by + 1)]
    else:
        px, py = [0, n], [0, m]
    c = REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dtype)
    # 从**落盘的用例数组**重算实际 h（dtype 舍入后），这是报告里写的那个数
    xr = np.asarray(c.x, dtype=np.float32)
    yr = np.asarray(c.y, dtype=np.float32)
    h = mean_h(xr, yr, float(np.float32(r)))
    return c, r, h


# ---------------------------------------------------------------- 运行
def run(exe, case, out, bn):
    raw, err = ab.run(exe, case, out, bn)
    if raw is None:
        return None, {}, err
    st = ab.parse_stat(err)
    dbg = {}
    for ln in err.split('\n'):
        if ln.startswith('DBG '):
            kk, vv = ln[4:].split('=')
            dbg[kk] = int(vv)
    return raw, dict(st, **dbg), err


# (name, n, m, d, k, dtype, htarget, ign, same, bx, by, bn 列表, 说明)
CASES = [
    ('c1',     448,   75,   3, 32, 'f32', 32,  False, False, 1, 1, (20, 40), '判题 c1：n=448 m=75 D=3 K=32'),
    ('c7',     448,   75,   3, 32, 'f16', 32,  False, False, 1, 1, (20, 40), '判题 c7：与 c1 同形只差 dtype'),
    ('c2',     4096,  20,   2, 32, 'f32', 32,  False, False, 4, 4, (20,),    '判题 c2：bx>1（多批）'),
    ('c8',     4096,  20,   2, 32, 'f16', 32,  False, False, 1, 4, (20,),    '判题 c8：bx=1 by>1'),
    ('c3',     16384, 1500, 2, 64, 'f16', 37,  False, False, 1, 1, (40, 20), '判题 c3：n=16384 m=1500（h=37 档）'),
    ('c3-h200',16384, 1500, 2, 64, 'f16', 200, False, False, 1, 1, (40,),    'c3 的密度上探：h=200（看 nhx>=16 门能不能开）'),
    ('c4',     20480, 6000, 2, 64, 'f32', 37,  False, False, 1, 1, (40,),    '判题 c4（m 由 25757 降为 6000 控时；armWorth 两值都真）'),
    ('c4-full',20480, 25757,2, 64, 'f32', 37,  False, False, 1, 1, (40,),    '判题 c4 原 m=25757（验 armWorth 与 m 无关）'),
    ('c5',     61440, 5148, 3, 64, 'f16', 37,  False, False, 1, 1, (40,),    '判题 c5：n=61440 m=5148 D=3 fp16'),
    ('c6',     8192,  52028,2, 16, 'f32', 300, False, False, 1, 1, (40,),    '判题 c6：m=52028（每核 1301 条）'),
    ('c6-256', 8192,  10240,2, 16, 'f32', 300, False, False, 1, 1, (40,),    'c6 临界内侧：每核 256 条'),
    ('c6-260', 8192,  10400,2, 16, 'f32', 300, False, False, 1, 1, (40,),    'c6 刚过临界：每核 260 条'),
    ('c6-n4k', 4097,  52028,2, 16, 'f32', 300, False, False, 1, 1, (40,),    'c6 的 n 下界 4097（9 个点块）'),
    ('c6-sm',  8192,  2048, 2, 16, 'f32', 300, False, False, 1, 1, (40,),    'c6 的小 m 复原：m=2048（51 条/核）——AGENTS「40/40 核 × 8 次/核」的复现探针'),
    ('ctl-ign',448,   448,  3, 32, 'f32', 32,  True,  True,  1, 1, (20,),    '负对照：ignSame 开 ⇒ 预期 IGNOK=0/ROWOK=0/M4N=0'),
    ('ctl-h12',448,   75,   3, 32, 'f32', 12,  False, False, 1, 1, (20,),    '负对照：h=12<16 ⇒ 预期 ROWQ>0 但 ROW16=0/M4N=0'),
    ('ctl-h64',448,   75,   3, 32, 'f32', 64,  False, False, 1, 1, (20,),    '正对照：h=64 ⇒ 预期 M4N=75（每条查询一次向量写）'),
]

KEY = ['ITER', 'BS', 'NSEG', 'IGNOK', 'SEGGOK', 'KOK', 'ROWOK', 'ROWQ', 'ROW16',
       'M4N', 'M4SLOT', 'NHS', 'NQSUM', 'CELLS', 'GRID', 'GOK', 'VGATE', 'SEGARM', 'SCALAR', 'BLKARM']


def main():
    only = [s.strip() for s in (sys.argv[1] if len(sys.argv) > 1 else '').split(',') if s.strip()]
    print('=' * 118)
    print('[v1710-idrow2] 行向量写路径执行计数 —— A 列 = %s / B 列 = %s' % (
        os.path.basename(os.path.dirname(os.path.dirname(PKG_REF))),
        os.path.basename(os.path.dirname(os.path.dirname(PKG_NEW)))))
    print('=' * 118)
    ex_a = compose(PKG_REF, 'A_ref', dbg=False)
    ex_b = compose(PKG_NEW, 'B_new', dbg=True)

    rows = []
    for (name, n, m, d, k, dt, h, ign, same, bx, by, bns, note) in CASES:
        if only and name not in only:
            continue
        print('')
        print('-' * 118)
        case, r, hreal = mkcase(name, n, m, d, k, h, dtype=dt, ign=ign, same=same,
                               bx=bx, by=by, seed=1000 + n + m + k + d + (7 if dt == 'f16' else 0)
                               + (100 if ign else 0) + (50 if bx > 1 or by > 1 else 0), cseed=1)
        print('%-9s n=%-6d m=%-6d D=%d K=%-3d %s  r=%.6g  实测 h(均值)=%.2f  %s' % (
            name, n, m, d, k, dt, r, hreal, note))
        for bn in bns:
            t0 = time.time()
            ra, sa, ea = run(ex_a, case, os.path.join(OUTD, '%s.b%d.A.txt' % (name, bn)), bn)
            rb, sb, eb = run(ex_b, case, os.path.join(OUTD, '%s.b%d.B.txt' % (name, bn)), bn)
            dt_s = time.time() - t0
            if ra is None:
                print('   bn=%-3d A 列崩溃: %s' % (bn, ea.split('\n')[-1][:100]))
                rows.append((name, bn, 'A_CRASH', {}, hreal, r))
                continue
            if rb is None:
                print('   bn=%-3d B 列崩溃: %s' % (bn, eb.split('\n')[-1][:100]))
                rows.append((name, bn, 'B_CRASH', {}, hreal, r))
                continue
            cmpv = ab.cmp_bytes(ra, rb)
            print('   bn=%-3d A/B 逐字节: %-10s  (%.1f s)  %s' % (
                bn, cmpv, dt_s, '' if cmpv == 'OK' else '<<<< 插桩改变了输出'))
            print('        ' + '  '.join('%s=%d' % (kk, sb.get(kk, -1)) for kk in KEY))
            rows.append((name, bn, cmpv, sb, hreal, r))

    # ---- 汇总表 ----
    print('')
    print('=' * 118)
    print('%-9s %3s %-9s %6s %6s %6s %6s %6s %6s %6s %6s' % (
        'cell', 'bn', 'A/B', 'h', 'ITER', 'BS', 'NSEG', 'SEGGOK', 'ROWOK', 'ROW16', 'M4N'))
    for (name, bn, cmpv, sb, hreal, r) in rows:
        print('%-9s %3d %-9s %6.1f %6d %6d %6d %6d %6d %6d %6d' % (
            name, bn, cmpv, hreal,
            sb.get('ITER', -1), sb.get('BS', -1), sb.get('NSEG', -1), sb.get('SEGGOK', -1),
            sb.get('ROWOK', -1), sb.get('ROW16', -1), sb.get('M4N', -1)))

    bad = [x for x in rows if x[2] != 'OK']
    print('')
    print('A/B 逐字节不一致或崩溃的格数 = %d / %d' % (len(bad), len(rows)))
    # 落一份机器可读的读数
    with io.open(os.path.join(OUTD, 'dump.txt'), 'w', encoding='utf-8', newline='\n') as f:
        for (name, bn, cmpv, sb, hreal, r) in rows:
            f.write('%s\t%d\t%s\th=%.3f\tr=%.6g\t' % (name, bn, cmpv, hreal, r))
            f.write('\t'.join('%s=%d' % (kk, sb.get(kk, -1)) for kk in KEY) + '\n')
    print('读数落盘: build/idrow2/_o/dump.txt')
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
