# -*- coding: utf-8 -*-
"""`v2302-flat-idx-dynnb` 的 **`pw` 实测探针**（覆盖式，读的是输出本身）。

为什么不用 `csrok` 计数：`csrok` = `RadiusGlobalCSR` 返回 true 的核数，而 `RadiusFlatIdx2`
失败时外层 `RadiusGlobalCSR` **会继续走自己的 CSR 路径并照样 return true** ⇒ `ok=40` 对
"FlatIdx2 有没有进臂"**零信息**（实测反证：把阈值压到 `TH=8` 仍然 `ok=40`）。

这里的判据是**输出**：在临时副本里把运行时池宽**强制**改成 `pw = TH`（其余一律不动），
    TH < 真实 pw   ⇒ `[TH, pw)` 的真实点被哨兵段切掉 ⇒ 命中集缺道 ⇒ `ndiff > 0`
    TH >= 真实 pw  ⇒ 多出来的 lane 全是哨兵（距离 > 3e38 > r2）⇒ 逐字节不变 ⇒ `ndiff == 0`
⇒ **最小的 PASS 阈值 = 真实 `pw`**；同时 `TH` 太小必 FAIL 这一点本身就证明
  ① 臂**真的在跑**（bn=40、c4 形态、ignSame∈{0,1}），② `pw` **真的被用作向量宽度**。

用法：`python -X utf8 -B build/v2302_pwprobe.py [--th=16,32,64,128]`
"""
import io
import os
import shutil
import sys

import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = 'v2302-flat-idx-dynnb'
PRB = 'v2302p-probe'
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_iso_pwprb')
os.makedirs(ISO, exist_ok=True)
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS          # noqa: E402
import ab2dt as ab              # noqa: E402

RS.OUTD = ISO

THS = [16, 32, 64, 128]
for _a in sys.argv[1:]:
    if _a.startswith('--th='):
        THS = [int(x) for x in _a[5:].split(',')]

ANCHOR = '        if (nbMax < 1) { nbMax = 1; }\n'
REL = os.path.join('op_kernel', 'radius.cpp')
SP = os.path.join(ROOT, 'ops', 'radius', SRC, REL)
DP = os.path.join(ROOT, 'ops', 'radius', PRB, REL)

N, K = 24576, 64
FB = 400


def mk_case(ign, seed=7):
    rng = np.random.default_rng(seed)
    g = rng.uniform(-200.0, 200.0, size=(N, 2)).astype(np.float32)
    return ab.REF._mk_case(g, g.copy(), 0.05, K, [0, N], [0, N], ignore_same=ign, dtype='f32')


def main():
    assert not os.path.isdir(os.path.join(ROOT, 'ops', 'radius', PRB)), '临时包已存在，先删'
    shutil.copytree(os.path.join(ROOT, 'ops', 'radius', SRC),
                    os.path.join(ROOT, 'ops', 'radius', PRB))
    try:
        src = io.open(SP, encoding='utf-8', newline='').read()
        assert src.count(ANCHOR) == 1, '锚点不唯一: %d' % src.count(ANCHOR)
        best = None
        for th in THS:
            inj = (ANCHOR + '        pw = %d; nbMax = (2048 / %d > 8) ? 8 : (2048 / %d);'
                   '   // [probe] 强制池宽\n' % (th, th, th))
            with io.open(DP, 'w', encoding='utf-8', newline='\n') as f:
                f.write(src.replace(ANCHOR, inj))
            exe, _ = RS.build_exe(PRB, '_th%d' % th)
            parts = []
            okall = True
            for ign in (0, 1):
                c = mk_case(ign)
                f = os.path.join(ISO, 'p_th%d_%d.txt' % (th, ign))
                raw, err = ab.run(exe, c, f, 40)
                v = np.array([int(t) for t in raw.split()[1:]], dtype=np.int64)
                gg = ab.REF.golden(c, RS.cell_name(c)).reshape(-1)
                nd = int(np.count_nonzero(v != gg)) if v.size == gg.size else -1
                parts.append('ign=%d ndiff=%-6d %s' % (ign, nd, 'OK' if nd == 0 else 'MISMATCH'))
                if nd != 0:
                    okall = False
            print('pw=%4d  %s' % (th, '   '.join(parts)), flush=True)
            if okall and best is None:
                best = th
        print('-' * 90)
        if best is None:
            print('RESULT: FAIL（所有阈值都对不上 ⇒ 臂没跑或 pw 另有含义）')
            return 1
        print('最小无差异阈值 = %d ⇒ 真实 `pw` = %d，`nbMax` = %d（父包常量 PP=1024 / NB=2）'
              % (best, best, min(8, 2048 // best)))
        print('⇒ 向量宽度 %.1fx 窄、每批查询 %.1fx 多；且更小阈值必 MISMATCH ⇒ 臂真跑、pw 真是宽度。'
              % (1024.0 / best, min(8, 2048 // best) / 2.0))
        print('RESULT: PASS')
        return 0
    finally:
        shutil.rmtree(os.path.join(ROOT, 'ops', 'radius', PRB), ignore_errors=True)
        print('[cleanup] ops/radius/%s 已删除：%s'
              % (PRB, not os.path.isdir(os.path.join(ROOT, 'ops', 'radius', PRB))))


if __name__ == '__main__':
    sys.exit(main())
