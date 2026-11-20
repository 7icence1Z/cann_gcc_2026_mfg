# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
R = r'D:\cann_gcc_2026_mfg'
p = R + r'\AGENTS.md'
t = io.open(p, 'rb').read().decode('utf-8')
assert '\r' not in t
n0 = len(t.encode('utf-8'))

# ---- 1) 事实 ③ 重写：早退轴已饱和 + 成本模型换成 p·100 ----
old3 = '''> ③ **榜首在 c4/c5 正好压在稠密扫 ALU 地板（450/197 µs）上 ⇒ 他们没做早退，且做的是全量扫** ⇒ 这两格的填充率低，早退不是那两格的解；
>    但网格后排第一的格变成了 **c6（66.65×）**，它的"网格退 2.57×"是本周期要修的第一件事。'''
new3 = '''> ③ **早退轴按「已饱和」结案（r1 逐行核实）**：`qfl` 逐查询 done 位 + 块循环 `remain>0` **在第 144 炮里早就有了**
>    （`L1042` / `L1208` / `L1268`；`RadiusVecGateScan` `L622/L676/L678`；fp16 臂、标量臂同样有）⇒ 再发"早退"会与 v332 **逐字节相同**，那一发已省下。
>    **成本模型同时换掉了**：第 144 炮之前的慢是 **MTE2 支配**（每条查询重读全量 `x`，c4 约 8 GB），网格后的残量是
>    **每候选 5 cycles 标量散列 vs 顺序向量 0.047 cycles/元素（差 100 倍）** ⇒ 反解 `p ≈ 20–27%` ⇒ `t/地板 = (1−p) + 100p`。
>    ⇒ **c4 的 25.61× 与 c6 的 2.57× 是同一个 `p·100` 项** ⇒ 把格内扫描向量化**同时修三格**，g5 因此升为第一优先。'''
assert t.count(old3) == 1
t = t.replace(old3, new3)

# ---- 2) 并发线改派 ----
oldh = '> **三条并发主线（均已派工，谁先绿谁发）**：'
newh = '> **五条并发主线（均已派工，谁先绿谁发；g5 升为第一优先）**：'
assert t.count(oldh) == 1
t = t.replace(oldh, newh)

oldg2 = '''> - **g2-grid → `ops/radius/v339-gridbail/`**：给网格加**数据驱动**的剪枝收益自检（首块统计 `cand/full`，>0.5 就 `return false` 交回全扫），
>   修 c6 的 2.57× 回退。**不许用形状阈值**（c6 的 shape 未知，猜错会把 c4/c5 一起关掉）。网格内部一行不动。'''
newg2 = '''> - **g2-grid → `ops/radius/v339-gridbail/`**：给网格加**摊薄门**（`qpc = ⌈m/ncores⌉ < 8 ⇒ return false`，建格税 `O(n)` 按核付、c1 每核只摊 2 条查询）
>   ＋ `cand/full > 0.5` 自检门。**靶子已从 c6 改成 c1**（`p≈20%` 时 `GRID_PRUNE_MAX=0.5` 对 c6 不触发）。网格内部一行不动。'''
assert t.count(oldg2) == 1
t = t.replace(oldg2, newg2)

oldr1 = '''> - **r1-rivals → `ops/radius/v341-earlyexit/`**：抄对手 A1 早退，但**升级成"x 块边界早退"**（网格的块按 index 升序推进 ⇒ 块边界早退对网格同样可证），
>   目标是 c4/c5/c6。若读成"三格逐格不变"⇒ 早退轴关闭，写进 `build/research/rivals/RIVALS.md` §6。'''
newr1 = '''> - **r1-rivals → `ops/radius/v342-gridbuild/`**：改派为**建格侧向量化**（直方图 `L1164–L1167`、前缀 `L1170–L1176`、稳定散列 `L1199–L1204` 共约 7 次/点标量 UB 访问）。
>   它正好是 **c1 的全部多余开销**（`n=4474 × 7 ≈ 31k` 标量访问 ≈ 25 µs vs 实测 46.2 µs）。r1 已把早退轴写进 `RIVALS.md` §6.5（含"已饱和"修正表）。'''
assert t.count(oldr1) == 1
t = t.replace(oldr1, newr1)

oldg1 = '> - **g1-2dtile → `ops/radius/v338-seggm/`**：`seg` 臂的 GatherMask，目标 **c3 = 2043 µs / 37.93×**（现排第三差）。'
newg1 = '''> - **g1-2dtile → `ops/radius/v338-seggm/`**：`seg` 臂的 GatherMask，目标 **c3 = 2043 µs / 37.93×**（现排第三差）。
> - **m1-micro → `ops/radius/v343-tinypro/`**：**固定启动开销**（c8 = 13.537 µs 已≈空 kernel 量级、榜首 5.177 ⇒ 我们每次启动多约 8 µs，这 8 µs 加在全部 8 格上，约 +1.4 均分）。'''
assert t.count(oldg1) == 1
t = t.replace(oldg1, newg1)

out = t.encode('utf-8')
assert len(out) < 65536, len(out)
io.open(p, 'wb').write(out)
print('AGENTS before', n0, '-> after', len(out), 'CRLF', t.count('\r'))
ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
print('ctrl =', ctrl)
