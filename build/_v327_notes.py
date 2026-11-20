# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
R = r'D:\cann_gcc_2026_mfg'

# ---------- ① v326b NOTES：第 138 炮读数（含 sid，唯一一处） ----------
P = R + r'\ops\radius\v326b-vecgate2\NOTES.md'
t = io.open(P, 'rb').read().decode('utf-8')
assert '\r' not in t
add = '''
## 9. 第 138 炮读数（2026-11-20 00:5x，sid `6aff282c85ad43bbe0daec0e`）

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| 判题 | **Runtime Error** | Skipped | Skipped | Skipped | Skipped | Skipped | Skipped | Skipped |
| µs | – | – | – | – | – | – | – | – |

**整表作废**（一个用例 RE ⇒ 其余 7 列全部 `Skipped`，AGENTS §0 那条"TLE 作废整表"同源）。

### 9.1 但这发不是白打的：**判据修复被真机证实了**

判据修复（把 `#define RADIUS_HAVE_VEC 1` 挪到 `[CORE-BEGIN]` **之外**）**成功了**，推理是二分的：
- 若向量段仍被排除 ⇒ 整份 `.cpp` 与 `v325` 在真机上的行为**逐字节相同** ⇒ 8/8 `Pass`、8 格 µs 与第 136 炮逐格相等（第 137 炮的实际读数）；
- 实际拿到的是 **`Runtime Error`** ⇒ 真机**执行了**以前没执行过的代码 ⇒ **向量段首次进入了真机构建与运行**。
⇒ **`[CORE-BEGIN]` 之外的 `#define` 是本项目"真机专用段开关"的第一个可用手段**，这条写进纪律。

### 9.2 RE 的候选原因（按可检验性排序，全部无法本地复现）

| # | 候选 | 为什么怀疑 | 第 139 炮如何处置 |
|---|---|---|---|
| C1 | **`CreateVecIndex` + `Muls(int32)` 造字节偏移表** | 全项目唯一没在**我们自己**的真机包里出现过的指令（只在 `refs/others` 的 pinv 里出现） | 退回 `SetValue` 标量造表（`v133` 的真机形态） |
| C2 | **`WholeReduceMax` 用标量 `uint64_t(64)` 计数型 mask** | 我们自己的真机包（`v133`）用的是 `m64[2]` 位型；计数型只在 pinv 里 | 两种**都发一次**，gate 取 OR |
| C3 | **gate 结果落点 `2r` vs `8r`** | pinv 三处互证 `2r`，`v133` 按 `8r` 读（其 WA 就被归因到这里） | 两种偏移**都读一次**，gate 取 OR |
| C4 | **跨流水排空从"每查询一次"改成"每块一次"**（32 条查询的 gate 攒在一起再读） | 新结构，无先例 | 保留（这是性能核心），但把 `VEC_QB` 降到 16 |
| C5 | **平面按块重填 `VEC_CH` 宽（不再按 `np` 全量物化）** | 尾块复用同一块 UB，残留通道值非零 | 每块先 `Duplicate(VEC_FAR)` ⇒ 残留通道 d2=inf ⇒ 门必关 |
| C6 | **尾块最后处理**（`v133` 是**最先**处理尾块） | 一阶差异，可能触发对齐/越界 | 改回"尾块先处理" |

**这一发的关键设计原则**：C1–C3、C6 全是"猜错就白掉一发"的不确定项 ⇒ **一律改成猜错也不致命**：
索引表退回确定可用的形态、gate 用**双假设 OR**（任一为真则必开门；猜错的那组只会多开门、不会漏命中）、
尾块先处理。代价只有几条常驻指令，换掉的是"又一个 30 分钟"。
'''
t = t.rstrip('\n') + '\n' + add
io.open(P, 'wb').write(t.encode('utf-8'))
print('v326b NOTES +', len(add), 'B')

# ---------- ② v327 NOTES：改写标题与要点 ----------
Q = R + r'\ops\radius\v327-vecgate3\NOTES.md'
s = io.open(Q, 'rb').read().decode('utf-8')
assert '\r' not in s
head_old = s.split('\n')
print('v327 NOTES 现有首行:', head_old[0][:80])
print('v327 NOTES 现有 § 标题:', [l for l in head_old if l.startswith('## ')][:12])
