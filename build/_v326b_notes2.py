# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'ops\radius\v326b-vecgate2\NOTES.md'
t = io.open(P, 'rb').read().decode('utf-8')
assert '\r' not in t
add = '''
### 8.3 相对 `v326-vecgate` 的两处**设备侧**修正（都在 `RADIUS_HAVE_VEC` 段内）

第 138 炮不只改判据，还按 `refs/others/code/op_kernel/pinv_pipeline.h` 的**逐字同构先例**修了两处：

**(a) `WholeReduceMax` 第三参改成标量 `uint64_t(64)`（计数形态）**
`pinv_pipeline.h:344` 原文：`WholeReduceMax(red, prod, uint64_t(64), static_cast<uint8_t>(full), 1, 1, 8);`
—— 同为"每 64 元素一组、多组"的归约。我原稿写的是 `uint64_t mask[2] = {~0ull, 0};`（**位型**形态），
那是同一变体里的**另一种**语义（`:346` 的 `summary[2]={0x5555&…}` 与 `pv_even_max` 用位型，`:344`/`pv_whole_max` 用标量计数）
⇒ 混用会让 mask 只覆盖 lane 6 一类，门几乎不开。现在逐字照抄 `:344` 的形态。

**(b) 结果布局三处互证 ⇒ 值在 `gg[2r]`、索引位型在 `gg[2r+1]`，dense 存放**
`:345` 尾段 `WholeReduceMax(red[full*2], prod[full*64], …)`（续写偏移 = `full*2` 元素）、
`:346` 汇总掩码 `0x5555`（只取**偶**位）、`:348` `red.ReinterpretCast<uint32_t>().GetValue(chunk*2+1)`（索引在奇位）
⇒ `dstRepStride=1` 就是 dense 的 2 元素/组。**门控只读 `gg[2r] > 0`**（不再 OR `2r+1`）：
索引的 uint32 位型当 float 读是 `1.4e-45` 级的正数，OR 上去会让**几乎每个块都开门**，直接吃掉全部收益。

**(c) 跨流水排空从「每条查询一次」改成「每块一次」**
32 条查询的 gate 各自落进独立槽（`VEC_QB*VEC_GS` = 32×40 float = 5 KB），一次 `V_S` 后统一做标量复核。
c4 的 `S_V`/`V_S` 次数从 `7600×128 ≈ 97 万` 降到 `128×40 核 ≈ 5 千` —— 这是原设计里最大的耗时可疑项。

**(d) `VEC_CH` 2048 → 1024**：`Gather` 的 count 在仓里只在 ≤1024 的量级被真机验证过（`v133` 的 `VEC_CHUNK=1024`、
`pinv` 的 `n`）；UB 从 ~74 KB 降到 ~41 KB（DD=3）。代价是每核块数翻倍、解交错次数翻倍 —— 记为下一发的调参项。

### 8.4 这一发若又"逐格与 136 炮相同"，还剩哪条路
只剩一种解释：`[CORE-BEGIN]` 之外的 `#define` 也没被真机构建看到（不可能——那是同一份 `.cpp`），
或者 `a.seg` 在用例 1/4/6 上其实是 `true`（`bx>1`）⇒ 分派被挡住。判定法：下一发**去掉 `!a.seg` 这项**，
只用 `!FP16 && a.n >= 256` 分派（若 c1 变快而 c2/c8 变慢/WA，就说明 `seg` 判据才是那三格的真门）。
'''
t = t.rstrip('\n') + '\n' + add
io.open(P, 'wb').write(t.encode('utf-8'))
print('OK, 字节 =', len(t.encode('utf-8')))
