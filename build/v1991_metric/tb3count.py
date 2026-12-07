# -*- coding: utf-8 -*-
"""c5 形状下 `RadiusCellExactFast` 的 `Tb` 覆盖计数（本地 CPU shim 插桩，非性能证据）。

## 为什么需要
`v1991-c5-nc80` 的机制是「nc=80 ⇒ 单格候选 al 减半 ⇒ Tb = min(4, 4096/al) 从 1..2 抬到 3..4」。
这是**计数事实**，不是时间事实 ⇒ 必须在判题拓扑（bn=40）下真数一遍：
有多少核、多少次 flush 真的拿到 `Tb >= 3`，否则机制可能一次没触发（`v1032`/`v1231`/`v1290` 的教训）。

## 怎么数（零语义改动）
- 只在本地 shim 的 TU 里、`RadiusCellExactFast` 的 `const int tt = Tb * al;` 之后插一行
  `v1991_log(...)`；包内 `ops/radius/<pkg>/op_kernel/radius.cpp` **一个字节都不动**。
- `v1991_log` 读 `::AscendC::g_bid_v`（drv1978 在每次 `Process()` 前设好的块号）⇒ 逐核归属。
- 打印到 stderr 的 `V1991 ...` 行，Python 侧聚合。

用法:
    python -X utf8 -B build/v1991_metric/tb3count.py [pkg ...]
默认同时跑 `v1987-all8-newrecord`（基线）与 `v1991-c5-nc80`（本包）做 A/B。
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
DRV = os.path.join(ROOT, 'build', 'v1978_all8', 'drv1978.cpp')
GXX = r'C:\mingw64\bin\g++.exe'
BN = 40

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

#   c5 画像：n ≈ 61440（v534 分箱 c5 ∈ [57344,65536)）、m ≈ 4000、D=3、fp16、k=32。
#   `half=400, r=6.0` 与常设 `_suite_cells.py` 的 `cells-c5like-f16-k64` 同口径（稀疏档）；
#   另加 `r=1.5` 一档看 `al` 对密度的敏感性（判题密度未知，两档都要能跑进 Tb>=3）。
CASES = [
    ('c5-f16-k32-r6.0', 61440, 4000, 3, 32, 6.0, 'f16'),
    ('c5-f16-k32-r3.0', 61440, 4000, 3, 32, 3.0, 'f16'),
    ('c5-f16-k32-r1.5', 61440, 4000, 3, 32, 1.5, 'f16'),
]

PROBE = r'''
// ===== [v1991 metric] 只在本地 shim TU 里存在的计数器 =====
namespace AscendC { extern int64_t g_bid_v; }
static int g_v1991_n = 0;
static void v1991_log(int dd, int used, int al, int tb, int nq, int cb) {
    ++g_v1991_n;
    fprintf(stderr, "V1991 bid=%lld dd=%d used=%d al=%d tb=%d nq=%d canB=%d\n",
            (long long)AscendC::g_bid_v, dd, used, al, tb, nq, cb);
}
'''

ANCHOR = '    const int tt = Tb * al;'
INJECT = '    v1991_log((int)DD, (int)used, (int)al, (int)Tb, (int)nq, canB ? 1 : 0);'


def build(pkg):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    with io.open(kernel, encoding='utf-8', newline='') as f:
        ksrc = f.read()
    assert ksrc.count(ANCHOR) == 1, 'anchor 不唯一: %d' % ksrc.count(ANCHOR)
    ksrc = ksrc.replace(ANCHOR, ANCHOR + '\n' + INJECT)
    ksrc = ksrc.replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')   # 同 test_nonvac.py
    kpath = os.path.join(HERE, '_k_%s.cpp' % pkg)
    with io.open(kpath, 'w', encoding='utf-8', newline='\n') as f:
        f.write(ksrc)
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    parts = [
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        PROBE,
        '#ifndef FPGATE_LAND\n#define FPGATE_LAND 8\n#endif',
        shim, 'using namespace AscendC;\n', '#define RADIUS_HAVE_VEC 1\n',
        '#include "%s"\n' % kpath.replace('\\', '/'),
        '#include "%s"\n' % DRV.replace('\\', '/'),
    ]
    tu = os.path.join(HERE, '_tu_%s.cpp' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(HERE, '_t_%s.exe' % pkg)
    # 编译一次约 40 s ⇒ 缓存（内核没变就复用 exe；TU 是内核的确定性产物，不进签名）
    if os.path.isfile(exe) and os.path.getmtime(exe) > os.path.getmtime(kernel):
        return exe
    p = subprocess.run([GXX, '-O1', '-std=c++17', '-w', '-o', exe, tu,
                        '-I', os.path.join(ROOT, 'build', 'v1978_all8', 'inc'),
                        '-I', os.path.join(ROOT, 'tools'),
                        '-I', os.path.join(ROOT, 'build', 'research', '2dtile'),
                        '-I', os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel')],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe


def records(err):
    recs = []
    for ln in err.split('\n'):
        if not ln.startswith('V1991 '):
            continue
        d = {}
        for it in ln[len('V1991 '):].split():
            k, v = it.split('=')
            d[k] = int(v)
        recs.append(d)
    return recs


def report(pkg, cname, n, m, d, k, r, dt, recs):
    print('  --- %s / %s  (n=%d m=%d D=%d k=%d %s r=%.2f bn=%d) ---'
          % (pkg, cname, n, m, d, k, dt, r, BN))
    if not recs:
        print('    ExactFast 一次都没跑（fail-closed 到旧路）⇒ 机制未触发')
        return False
    nq_all = sum(x['nq'] for x in recs)
    nq_b = sum(x['nq'] for x in recs if x['canB'])
    cores = {}
    for x in recs:
        cores.setdefault(x['bid'], []).append(x)
    tb_hist = {}
    for x in recs:
        tb_hist[x['tb']] = tb_hist.get(x['tb'], 0) + 1
    als = sorted(x['al'] for x in recs)
    core_max = {b: max(x['tb'] for x in xs) for b, xs in cores.items()}
    core_ok = sum(1 for b, t in core_max.items() if t >= 3)
    print('    ExactFast 调用 %d 次 / 涉及 %d 个核（bn=%d）'
          % (len(recs), len(cores), BN))
    print('    al: min=%d p50=%d max=%d   ⇒ Tb 分布(call): %s'
          % (als[0], als[len(als) // 2], als[-1],
             ', '.join('Tb%d×%d' % (t, c) for t, c in sorted(tb_hist.items()))))
    print('    逐核 max Tb >= 3 的核数 = %d / %d' % (core_ok, len(cores)))
    print('    查询覆盖: canB 路径 %d / %d lane-query = %.1f%%'
          % (nq_b, nq_all, 100.0 * nq_b / max(nq_all, 1)))
    return True


def main():
    argv = [a for a in sys.argv[1:] if not a.startswith('-')]
    pkgs = argv if argv else ['v1987-all8-newrecord', 'v1991-c5-nc80']
    for pkg in pkgs:
        exe = build(pkg)
        for (cname, n, m, d, k, r, dt) in CASES:
            seed = (zlib.crc32(cname.encode('utf-8')) & 0xFFFF) + 17
            _, c = ab.case_of(cname, n, m, d, k, r, ign=False, dtype=dt, seed=seed, half=400)
            cpath = os.path.join(HERE, '_c_%s.txt' % cname)
            opath = os.path.join(HERE, '_o_%s.txt' % cname)
            REF.dump_case(c, cpath)
            p = subprocess.run([exe, cpath, opath, str(BN), '0', 'A', '0'],
                               capture_output=True, text=True,
                               encoding='utf-8', errors='replace')
            if p.returncode != 0:
                print('  %s RC=%d %s' % (cname, p.returncode, (p.stderr or '')[:200]))
                continue
            report(pkg, cname, n, m, d, k, r, dt, records(p.stderr or ''))
    print('RESULT: done')


if __name__ == '__main__':
    main()
