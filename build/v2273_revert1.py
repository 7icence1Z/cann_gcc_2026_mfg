# -*- coding: utf-8 -*-
"""v2273 回退 1：把 `kW` 判据还原成父包的 `(k & 7) != 0`。

理由（三条，全部来自本仓既有事实，不是推理）：
1. **父包 L4202-4206 明写这两个量必须分开**，并记录了代价：「两个判据必须分开（**P4 验证 22 例 A==B 失败**换来的）」。
   原话还直接点名了本包要改的那一族：「k%8!=0 而 k%4==0（k=4/12/20/28…）**仍需 kW**：行只写 kk*8=32 B 的整数倍，
   但**取数是按 8 lane 一组走的，绕开掩码会把 [k,rst) 的非命中槽写脏**」。
   而 `kAln = (k & 3) != 0`（L4217）**本来就已经是**「行首对齐量」，父包早已分离出去。
2. 我自己复核到同一危险：`nc8 = (cnt + 7) & ~7`（两处），`k=12, cnt=12 ⇒ nc8=16 > kk=12`。
   `rst=16` 时正好落在行内；`rst=kk=12` 时这 16 lane **越过行宽**写进下一查询的槽
   ⇒ 若下一查询 `cnt=0`（不执行 `Cast`）则残留脏 j ⇒ `o1` 该行非 `-1` ⇒ **静默 WA**。
   ⇒ 「`!kW ⇒ kk8==kk`」这条父包依赖的不变量（L5348 注释）在 `k%8!=0` 下**不成立**，不是修一处 `nc8` 就能收口。
3. 实测无覆盖：`v2273_c6k.py` 13 例 `bn=40` 全部 `C6DBG call=40 **true=0**`
   ⇒ 臂在 `n=8192` 时被 `!picked` 容量闸整体拒绝，**改动一从未执行**。
"""
import io, os

P = r'ops\radius\v2273-c6-diro1\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in s

OLD = '    const bool kW = ((a.k & 3) != 0);\n    const bool kAln'
NEW = ('    //   ===== [v2273 · DIRO1 结论] `kW` **不能**放宽成 `(k & 3) != 0`（已回退）=====\n'
       '    //   父包记录「P4 验证 22 例 A==B 失败」，且 `kAln`（下一行）本来就是分离出来的行首对齐量。\n'
       '    //   对齐账本身是对的（`o1` int64 ⇒ 行首 32 B 对齐 ⇔ `k % 4 == 0`），但 `kW` 还管 8-lane 补位/掩码；\n'
       '    //   要吃到这口收益必须走「`kDir = (k&3)==0` 直写 `kk*8` 且**保留** `rst = ceil8(k)`」，见 NOTES §4。\n'
       '    const bool kW = ((a.k & 7) != 0);\n    const bool kAln')
assert s.count(OLD) == 1, 'kW 回退锚点 %d' % s.count(OLD)
s = s.replace(OLD, NEW)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('REVERT OK bytes=%d lines=%d' % (len(s.encode('utf-8')), s.count('\n')))
