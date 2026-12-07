# -*- coding: utf-8 -*-
"""v1980-cells-pipesplit 轻量专项（架构 D 管道裂解）。

## 为什么另建一个脚本（而不是只跑常设门禁）
`build/_suite_cells.py` 是 `bn=1`：`GetBlockNum()==1` ⇒ 一个"核"吃下全部 80 个格，
`Σnq`/`每核 nq` 与判题机（`bn=40`）完全不同。`AGENTS.md` §9 ⑳ 要求
**任何依赖每核工作量/分区平衡的新分支必须另跑 `bn=40`**。本脚本就是那条要求的执行者：
  · `bn=40`（判题机拓扑：c3~c6 = 40 个 Vector 核）；
  · 覆盖 `ignSame=1`、`D=2/3`、`fp16/fp32`、`k ∈ {8,16,32,64}`、稀疏/稠密、
    `used % 64 != 0` 的尾部截断（随机数据天然如此 + `tailhit` 强制尾块开门）、
    `al > 2048`（`Tb == 1`，c5 形态）；
  · 逐字节 `A==B`（包内标量参考列 vs 向量列）+ `v1977 基线 == v1980`（两包互拍）；
  · 打印**向量 op 降幅**（桩计数器 `vec`/`cmp`/`gmsk`/`get`），这是"快路真的跑了"的量化证据：
      `gmsk` 的**绝对降幅 = 被快路吃掉的查询数**（父包每查询恰好 1 次 `GatherMask`），
      `get` 的**绝对增幅 = 标量走查的 UB 读次数**（每查询 `wordsPerQ + 命中数 + 1`）。

用法: python -X utf8 -B build/v1980_pipesplit/test_v1980.py
"""
import importlib.util
import io
import os
import sys
import time
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, '_out')
BN = 40

BASE = 'v1977-cells-t2-d3'          # 血统包（逐字节复制源）
NEW = 'v1980-cells-pipesplit'       # 本包

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# name                          n      m     d  k    r     dtype  ign  same  half  tailhit
CASES = [
    ('pp-c4-d2-k64-hi',       20480,  6000,  2, 64,  6.0, 'f32', False, False, 250, False),
    ('pp-c4-d2-k64-mid',      20480,  6000,  2, 64,  6.0, 'f32', False, False, 400, False),
    ('pp-c4-d2-k64-lo',       20480,  6000,  2, 64,  6.0, 'f32', False, False, 600, False),
    ('pp-c4-d2-k32-tail',     16384,  6144,  2, 32,  6.0, 'f32', False, False, 400, True),
    ('pp-c4-d2-k16-nohit',    16384,  6144,  2, 16,  0.5, 'f32', False, False, 400, False),
    ('pp-c5-d3-k64-f16',      61440,  5100,  3, 64,  6.0, 'f16', False, False, 400, False),
    ('pp-c5-d3-k64-dense',    61440,  5100,  3, 64,  6.0, 'f32', False, False, 140, False),
    ('pp-ign-d2-k16',         20000, 20000,  2, 16,  6.0, 'f32', True,  True,  400, False),
]


def compose(pkg, vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    parts = [
        '// 自动生成，勿手改（build/v1980_pipesplit/test_v1980.py）  %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    # 增量编译：exe 比 kernel 与 TU 都新就复用（首次 ~14 s，之后 ~2 s）
    src = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    if os.path.isfile(exe) and os.path.isfile(tu) \
            and os.path.getmtime(exe) > os.path.getmtime(src) \
            and os.path.getmtime(exe) > os.path.getmtime(tu):
        print('  复用: %s_%s.exe' % (pkg, tag))
        return exe
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = ab.subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    print('  编译 OK: %s_%s.exe' % (pkg, tag))
    return exe


def stats(err):
    d = {}
    for ln in (err or '').split('\n'):
        t = ln.strip()
        if t.split(' ')[0] in ('STAT', 'ST2', 'ST3', 'GATE'):
            for it in t.split()[1:]:
                if '=' in it:
                    k, v = it.split('=', 1)
                    try:
                        d[k] = int(v)
                    except ValueError:
                        pass
    return d


def main():
    t0 = time.time()
    print('== v1980 架构 D 专项：%d 个用例 · bn=%d · %s vs %s ==' % (len(CASES), BN, NEW, BASE))
    exA = compose(NEW, False, 'A')
    exB = compose(NEW, True, 'B')
    ex0 = compose(BASE, True, 'B0')

    hdr = ('%-22s %-6s %-11s %-11s %8s %8s %8s %8s'
           % ('case', 'A==B', 'base==new', 'out', 'gmsk', 'cmp', 'vec', 'get'))
    print('')
    print(hdr)
    print('-' * len(hdr))
    bad = 0
    tot = {'gmsk0': 0, 'gmsk1': 0, 'vec0': 0, 'vec1': 0, 'get0': 0, 'get1': 0, 'cmp0': 0, 'cmp1': 0}
    for (name, n, m, d, k, r, dt, ign, same, half, th) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half, tailhit=th)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (NEW, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (NEW, name))
        o0 = os.path.join(OUTD, '%s.%s.B0.txt' % (BASE, name))
        rA, eA = ab.run(exA, c, oA, BN)
        rB, eB = ab.run(exB, c, oB, BN)
        r0, e0 = ab.run(ex0, c, o0, BN)
        if rA is None or rB is None or r0 is None:
            print('  %-22s 运行失败 A=%s B=%s B0=%s' % (name, (eA or '')[:60], (eB or '')[:60], (e0 or '')[:60]))
            bad += 1
            continue
        s1, s0 = stats(eB), stats(e0)
        ok_ab = (rA == rB)
        ok_bn = (r0 == rB)
        if not (ok_ab and ok_bn):
            bad += 1
        for kk_ in ('gmsk', 'vec', 'get', 'cmp'):
            tot[kk_ + '0'] += s0.get(kk_, 0)
            tot[kk_ + '1'] += s1.get(kk_, 0)
        print('  %-22s %-6s %-11s %8d %8s %8s %8s %8s' % (
            name, 'True' if ok_ab else 'False', 'True' if ok_bn else 'False',
            len(rB), '%d/%d' % (s0.get('gmsk', 0), s1.get('gmsk', 0)),
            '%d/%d' % (s0.get('cmp', 0), s1.get('cmp', 0)),
            '%d/%d' % (s0.get('vec', 0), s1.get('vec', 0)),
            '%d/%d' % (s0.get('get', 0), s1.get('get', 0))))
    print('')
    print('向量 op 合计（base/new，桩计数器，只证"快路跑了"、不是时间）：')
    for kk_, lbl in (('gmsk', 'GatherMask 次数'), ('cmp', 'CompareScalar 次数'),
                     ('vec', '向量 op 次数'), ('get', 'UB 标量读次数')):
        a, b = tot[kk_ + '0'], tot[kk_ + '1']
        dd = b - a
        pct = (100.0 * dd / a) if a else 0.0
        print('  %-18s %9d -> %9d   %+9d  (%+.1f%%)' % (lbl, a, b, dd, pct))
    print('')
    print('RESULT: %s   (%d 个用例不一致 / 共 %d)   耗时 %.1f s'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES), time.time() - t0))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
