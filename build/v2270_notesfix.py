# -*- coding: utf-8 -*-
# 把 NOTES.md 里两处不严谨的地方改准：① 行号口径；② `rst-1 >= k` 的证明写成一行干净的推导。
import io
P = r'ops\radius\v2270-c6-batch\NOTES.md'
s = io.open(P, encoding='utf-8', newline='').read()

old1 = '| 行 | 位置 | 改法 |'
new1 = '| 行（本包实测） | 位置 | 改法 |'
assert s.count(old1) == 1
s = s.replace(old1, new1)

tbl_old = """| 5289 | postS 向量腿（c6 死路，留对称） | 尾槽写取代 `pCN` |
| 5395 | **spOK 分批腿（c6 活路）** | 尾槽写取代 `pCN` |
| 5447 | useHalo 腿 | 同上 |
| 5500 | 单行标量腿 | 同上，并自带 `PipeBarrier<PIPE_ALL>` |
| 5531 | 空查询腿 | 批次预填 0 + 一道屏障 |
| 5557 | 阶段 6 的 `u.dd` 装载 | kW 下改为「尾槽读回」 |
| 5590 | 阶段 6 批次循环内 | `for t<nb: u.dd[tb+t] = row32[t*rst+rst-1]` ＋ 屏障 |"""
tbl_new = """| **L5274** | postS 向量腿（c6 死路，留对称） | `rw.SetValue(kk8-1, cnt)` 取代 `pCN` |
| **L5384** | **spOK 分批腿（c6 活路）** | `u.row32.SetValue(tq*kk8 + kk8-1, cnt)` 取代 `pCN` |
| **L5461** | useHalo 腿 | 同上 |
| **L5516** | 单行标量腿 | 同上，并自带 `PipeBarrier<PIPE_ALL>` |
| **L5549** | 空查询腿 | 批次预填 0 + 一道屏障 |
| **L5583** | 阶段 6 的 `u.dd` 装载 | kW 下**跳过** `DataCopyPad(u.dd, gCN…)` |
| **L5620-5621** | 阶段 6 批次循环内 | `u.dd[tb+t] = row32[t*rst + rst-1]` ＋ 屏障 |
| **L5401-5417** | ② 合并写 | `qi0m` / `kwCont` 守卫 + 1 次 `nb*rst*4 B` DMA/批 |"""
assert s.count(tbl_old) == 1
s = s.replace(tbl_old, tbl_new)

bad = """   ⚠️ **这是本包最大的单点风险**：`rst = (k+7)&~7`，`rst-1 ≥ k` 要求 `k mod 8 ∈ {0..7}` 时 `rst-1 = k + (7 - k%8) - 1 ≥ k` ⇔ `k%8 ≤ 7` 恒真… **实际`rst-1 ≥ k` ⇔ `k%8 == 0` 或 `k%8 == 1`？** 逐档核过：
   `k=9→rst 16→slot 15 ≥ 9 ✓；k=15→16→15 ✓；k=17→24→23 ✓；k=31→32→31 ✓；k=23→24→23 ✓`——
   **恰好都成立**（`rst-1 ≥ k` ⇔ `k%8 != 7`；`k%8==7` 时 `rst = k+1`、`rst-1 = k` 也成立）⇒ **恒真**，无重叠风险。"""
good = """   **尾槽与命中区是否重叠（本包最大单点风险）已证**：kW ⇒ `k % 8 != 0` ⇒ `rst = (k+7)&~7 ≥ k+1`
   （`k%8==7` 时 `rst = k+1`，其余 `rst ≥ k+2`）⇒ `rst-1 ≥ k` **恒成立**（命中只占 `[0,k)`），逐档核过
   `k=9/10/15/17/23/31 → slot 15/15/15/23/23/31`，全部 `≥ k` ✓ ⇒ 无重叠。"""
assert s.count(bad) == 1
s = s.replace(bad, good)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('NOTES fixed, bytes=%d' % len(s.encode('utf-8')))
