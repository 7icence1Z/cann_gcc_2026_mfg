# -*- coding: utf-8 -*-
"""基线与交付**同进程、同 case 字典、背靠背**对比：`Gather` 计数与 `SetValue` 计数。

为什么要重跑而不是读两份日志（AGENTS §8.3 的坑）：两份日志是两次独立进程跑出来的，
  本机实测同一个用例跨进程读出的 `set` 会在 6/68 个用例上对不上（临时文件/缓存串味），
  而同进程背靠背读出的差恰好是设计值（16 / 72）⇒ **只认同进程读数**。

判据：
  ① 基线 `Gather` 数 = DD × 块数（DD=2/3），交付 = 0 ⇒ 三处 `Gather` 真的被替掉；
  ② `SetValue` 差 = 掩码一次性构建的种子数（DD=2: 2×8=16；DD=3: 3×24=72），**与块数无关**；
     与块数成正比就说明掩码构建被放进了块循环 = 设计错。
用法：python -B build\\cb01\\gmask\\_cmp_base.py
"""
import importlib.util
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))

_spec = importlib.util.spec_from_file_location('runinst', os.path.join(HERE, '_run_inst.py'))
ri = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ri)
ab = ri.ab

CASES = ri.REG + ri.TAIL + ri.DENS
exD = ri.compose(True, 'cmpD')
exB = ri.compose(True, 'cmpB', ri.KERN_BASE)

print('%-24s %5s %5s %5s %6s %6s %6s' % ('case', 'blk', 'gBase', 'gDeliv', 'dSet', 'setB', 'setD'))
bad = 0
TGb = TGd = TSb = TSd = 0
for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
    sd = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _n, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=sd, same=same, half=half)
    sfx = name.replace(':', '_').replace('.', 'p')
    oB = os.path.join(ri.OUTD, 'cmpB_%s.txt' % sfx)
    oD = os.path.join(ri.OUTD, 'cmpD_%s.txt' % sfx)
    rB, eB = ab.run(exB, c, oB, 1)
    rD, eD = ab.run(exD, c, oD, 1)
    iD, _g1, dlsD, blkD, stD = ri.parse(eD)
    iB, _g2, _d2, _b2, stB = ri.parse(eB)
    gB, gD = stB.get('gath', -1), stD.get('gath', -1)
    sB, sD = int(iB['set']), int(iD['set'])
    exp = 72 if d == 3 else 16
    ok = (gD == 0) and (gB == d * len(blkD)) and (sD - sB == exp) and (rB == rD)
    if not ok:
        bad += 1
    TGb += gB; TGd += gD; TSb += sB; TSd += sD
    print('%-24s %5d %5d %5d %+6d %6d %6d%s'
          % (name, len(blkD), gB, gD, sD - sB, sB, sD, '' if ok else '  <<<'))
print('')
print('合计: 用例=%d  Gather 基线=%d 交付=%d   SetValue 基线=%d 交付=%d (差 %+d)'
      % (len(CASES), TGb, TGd, TSb, TSd, TSd - TSb))
print('RESULT: %s  (不符 %d / %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
