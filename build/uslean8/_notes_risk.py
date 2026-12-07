# -*- coding: utf-8 -*-
import io

p = 'ops/radius/v2475-us4prep/NOTES.md'
s = io.open(p, encoding='utf-8', newline='').read()
anchor = '本包**没有**新增写 UB 的语句'
add = ('**本包唯一的真机风险**（仿真查不出来）：`SetFlag<MTE2_V>` 与 `DataCopyPad`(y) 都是 MTE2 pipe 上的指令，\n'
       '依赖「编译器/硬件不在两者之间重排」。AscendC 的 flag 是硬件指令、DMA 是 intrinsic，正常不会重排；\n'
       '若真机上这道拆分被当成同批完成，读数会落在预登记的反证档（≤1 %）——**那就是答案本身**。\n\n')
if anchor not in s:
    raise SystemExit('anchor missing')
s = s.replace(anchor, add + anchor)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok', len(s.encode()))
