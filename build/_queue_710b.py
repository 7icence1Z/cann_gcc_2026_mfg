# -*- coding: utf-8 -*-
"""QUEUE §7.10.5 重写：v350 从"只摘探针 1"升级为"网格臂里所有无背书用法一次性退回已证形态"。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\build\overnight\QUEUE_1120.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t

H1 = '### 7.10.5 第 150 炮预登记'
H2 = '### 7.10.6 顺带钉死的两条'
i1 = t.index(H1)
i2 = t.index(H2)
assert i1 < i2

NEW = """### 7.10.5 第 150 炮预登记 = `v350-noprobe1`（已武装 05:55:00，md5 `954F6F2C939638D261CB80CD76394A8D`，91188 B）

**发射前 20 分钟改过一次设计**（第一版只摘探针 1，md5 `C23A613B…`，已作废未发）。改的原因是一条必须先修的隐患：
第 148 炮的 `x342` 里 `gLsb`（掩码 32 位字内的位序：LSB-first 还是 MSB-first）**是个猜测** —— 探针 1 本来就是为测它而发、结果崩了。
若位序猜错，自剔除会**清错一位**（白丢一个有效邻居 + 多算自己）⇒ 用例 3 会读 **`Wrong Answer`** 而不是 `Runtime Error`，
而判题"首败后不回传"会把 **c4–c6 的读数一起吞掉** ⇒ 那一发就白烧了。
⇒ 现在把"清掩码位"整段删掉，改成**取出时逐槽跳过**（`g == qbase+q ⇒ continue`），与 `v332` 标量内层逐位同口径，**完全不碰掩码**。

**本包 = 网格臂里所有"无真机背书"的用法一次性退回已证形态（五处，全部是删/改用已证写法）**：

| # | `v342` 的写法 | 问题 | 本包 |
|---|---|---|---|
| A | 「探针 1」整块（`L1000–L1045`，46 行，进函数无条件跑） | 两次 `GatherMask` 数数试验；`CompareScalar` 后立刻标量 `GetValue` | **删** |
| B | `LocalTensor<uint32_t> mk32(TPosition::VECCALC, oMK, LV_MK/4u)` | 独立句柄当掩码，无背书（`v344` 用同一对象转型） | **删句柄** ⇒ `mk8.ReinterpretCast<uint32_t>()` |
| C | `if (a.ignSame) { … mk32.SetValue(w, mw & ~(1u << bit)) }` | 依赖未测出的掩码位序；猜错 = WA 且丢读数 | **删** |
| D | 自剔除靠改掩码 | 同上 | **取出时逐槽跳过**（`v332` 同口径） |
| E | `take = min(selCnt, kk−cntq)` 再写 `take` 个 | 与 D 组合会漏槽 | 循环条件 `t < selCnt && cntq < kk` |

⇒ **此后网格臂里唯一没有真机背书的调用只剩一个：`GatherMask` 的 `dst ≠ src0` 形态**（`v344` 真机 8/8 跑过的是 in-place）。
验证链：kernel **91188 B** / 1521 行 / crlf 0；UB 与 `v342` **逐位相同**（74176 / 92480 B，未动任何槽）；
门禁 `RESULT: PASS`（S6 同格 `wrap-attr-global-scan-beyondclamp`）；**向量段真编译 `rc=0`**（core 56854 B，TU 83915 B）。

| 读数 | 判据 | 下一步 |
|---|---|---|
| **c3 `Pass`，c4–c6 出读数** | 崩因是 A/B/C 之一（最可能是 A） | 先按 `build/_expect148.py` 的 A/B/C/D 表算兑现档位（全额兑现 ⇒ 均分 16.11→48.51）；再逐格报 `t/tbest` |
| **c3 `Wrong Answer`** | **已经不崩** = 稠密扫跑通（这是好消息）；但 c4–c6 读数会被吞 | 抄 `precision` 进台账，先修语义（优先查 `RadiusPut` 槽号口径与 `qfl` 提前退出） |
| **c3 仍 `Runtime Error 507035`** | A/B/C 全部无辜 ⇒ 病灶 = `GatherMask` 的 `dst ≠ src0` | 第 151 炮 = `build/_mk_v351.py`（in-place，每查询重建恒等表，代价约 +9%） |
| c1/c2 明显变差（>2×） | 摘块不该影响标量臂 | 停下核对 diff |
| `TLE` | 稠密扫跑通但极慢 | 转调 `GRID_QMAX` 轮数，别再动块宽 |

"""
t = t[:i1] + NEW + t[i2:]
assert '\r' not in t
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']
open(P, 'wb').write(t.encode('utf-8'))
print('QUEUE_1120.md -> %d B' % len(t.encode('utf-8')))
