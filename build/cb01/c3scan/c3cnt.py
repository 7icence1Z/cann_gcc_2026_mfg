# -*- coding: utf-8 -*-
"""c3scan —— 在**判题形状**（m=1250, n=16385, D=2, k=64, fp16, bn=40）上，
用本仓 CPU shim 跑**未改动的 v940 `RadiusGridScan<2,true>`**，数出
「真实扫过的（查询,块）对数」= `GatherMask` 调用次数。

★ 这不是性能证据（本机无 NPU）。它只数**结构性次数**：
   一条查询到底扫了几个 2048 点块 = `bq`。`c3x` 说 2.07，`c3scan` 的任务书算术说 8~10。
   这个数直接把两者分开，且与任何 cycle 单价无关。

用法: python -B build\\cb01\\c3scan\\c3cnt.py [n] [m] [k] [dtype]
"""
import importlib.util
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v940-c2vec'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL
OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// c3scan 生成: %s %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列: 标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    import subprocess
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


def stats(err):
    """ab.parse_stat 只认 STAT/GATE；gmsk 在 ST3、gath/dcCalls 在 ST2 ⇒ 自己收。"""
    d = {}
    for ln in (err or '').split('\n'):
        for pre in ('STAT ', 'ST2 ', 'ST3 ', 'GATE '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        a, b = it.split('=', 1)
                        try:
                            d[a] = int(b)
                        except ValueError:
                            pass
    return d


def hits_of(n, m, d, r, half=400, step=0.5, seed=4242):
    """独立复算每个查询的**总命中数** h（与 case_of 同种子同云）。
    坐标是 0.5 的整数倍、|x|<=200 ⇒ fp16 表示**无损**（11 bit 尾数到 1024 都是精确的），
    所以 h 与 dtype 无关、与内核的 fp32 距离也逐位同判（差值/平方/和全在 fp32 精确域内）。"""
    import numpy as np
    rng = np.random.default_rng(seed)
    gx = ab.cloud(rng, n, d, half)
    if n == m:
        gy = gx.copy()
    else:
        gy = ab.cloud(rng, m, d, half)
    r2 = float(r) * float(r)
    hs = np.zeros(m, dtype=np.int64)
    for i in range(m):
        dx = gx[:, 0] - gy[i, 0]
        dy = gx[:, 1] - gy[i, 1]
        hs[i] = int(np.count_nonzero(dx * dx + dy * dy <= r2))
    return hs


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 16385
    m = int(sys.argv[2]) if len(sys.argv) > 2 else 1250
    k = int(sys.argv[3]) if len(sys.argv) > 3 else 64
    dt = sys.argv[4] if len(sys.argv) > 4 else 'f16'
    bn = 40                                   # 判题拓扑（budget/REPORT §2.4）
    print('形状: n=%d m=%d D=2 k=%d dtype=%s bn=%d  NB=2048  => 块/查询(全扫) = %d'
          % (n, m, k, dt, bn, (n + 2047) // 2048))
    exe = compose(True, 'B')
    if len(sys.argv) > 5 and sys.argv[5] == 'verify':
        # A 列 = 标量链（不定义 RADIUS_HAVE_VEC）；与 B 列逐字节比 ⇒ 证明本次 fixture 上
        # 向量臂（RadiusGridScan）真的跑通且正确，下面的计数才有意义。
        exeA = compose(False, 'A')
        for r in [11.0, 20.0, 34.0]:
            _nm, c = ab.case_of('c3v-r%g' % r, n, m, 2, k, r, dtype=dt, seed=4242)
            ra, ea = ab.run(exeA, c, os.path.join(OUTD, 'va_%g.txt' % r), bn)
            rb, eb = ab.run(exe, c, os.path.join(OUTD, 'vb_%g.txt' % r), bn)
            print('  r=%-6g A/B = %s   (A gmsk=%d B gmsk=%d cmp=%d)' % (
                r, ab.cmp_bytes(ra, rb), stats(ea).get('gmsk', -1),
                stats(eb).get('gmsk', -1), stats(eb).get('cmp', -1)))
        return 0
    print('')
    hdr = '%-6s %-7s %-7s %-8s %-7s %-8s %-7s %-7s %-6s %-8s %-8s %-7s' % (
        'r', 'h均', 'h中位', '满K率', 'gmsk', 'bq', '块迭代/核', 'gath', 'cmp', 'set', 'get', 'set/槽')
    print(hdr)
    print('-' * len(hdr))
    for r in [11.0, 14.1, 16.0, 18.0, 20.0, 24.0, 28.0, 34.0, 48.0]:
        _nm, c = ab.case_of('c3-r%g' % r, n, m, 2, k, r, dtype=dt, seed=4242)
        hs = hits_of(n, m, 2, r)
        raw, err = ab.run(exe, c, os.path.join(OUTD, 'out_%g.txt' % r), bn)
        if raw is None:
            print('  r=%-6g 运行失败: %s' % (r, err))
            continue
        d = stats(err)
        gmsk = d.get('gmsk', -1)
        bq = gmsk / float(m) if gmsk > 0 else 0.0
        import numpy as np
        nslot = 64 * m            # 满 K 时的槽数（判题上 c3 的 K 是满的）
        print('%-6g %-7.1f %-7d %-7.1f%% %-8d %-7.3f %-8.2f %-8d %-7d %-8d %-8d %-7.2f' % (
            r, hs.mean(), int(np.median(hs)), 100.0 * np.count_nonzero(hs >= k) / float(m),
            gmsk, bq, d.get('dcCalls', -1) / float(bn), d.get('gath', -1), d.get('cmp', -1),
            d.get('set', -1), d.get('get', -1), d.get('set', -1) / float(nslot)))
    return 0


sys.exit(main())
