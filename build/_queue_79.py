# -*- coding: utf-8 -*-
"""QUEUE_1120.md §7.9：第 147 炮读数 + 包线表 + 第 148 炮预登记。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\build\overnight\QUEUE_1120.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t
before = len(t.encode('utf-8'))

# §7.1 标题与 §7.2 的 c3 行已就地订正（2026-11-20 05:12，手改，勿重复执行）

ADD = """

---

## §7.9 第 147 炮读数 + 包线表 + 第 148 炮预登记（**2026-11-20 05:10**）

### 7.9.1 第 147 炮 = 编译过 + 用例 3 `Runtime Error`

```
sid 6aff622185ad43bbe032d092   v340-gridgm（md5 556E254F…）   04:54:57
c1 Pass prec=1   49.077 µs        c2 Pass prec=1   13.700 µs
c3 Runtime Error                 c4–c8 Skipped                  ⇒ 整表作废
判题原文：[Execution failed] returncode=2 / ACL error 507035
```

**这一发净赚两条硬事实**（即使表作废也不亏）：
1. **编译面全清**：`CMPMODE::GT`、`CreateVecIndex<int32_t>`、`GatherMask` 的 int32 形态与 `{1,1,0,0}` 第 6 参 —— 第 146 炮那两条编译错对应的形态**全部由真机背书**。
2. **用例映射被真机改写**：v332→v340 的 diff **只落在 `RadiusGridScan` 一个函数内**，而 1/2 走标量臂全 `Pass`、用例 3 崩 ⇒ **用例 3 进的就是网格路**。
   ⇒ **网格臂 = c3 / c4 / c5 / c6 四格**；「c3 = fp16 臂」这条用了很久的映射**作废**（§7.1 标题已就地改）。
   ⇒ 连带：任何 fp16 包都不许再记「靶 c3」的账；c3 的 37.93× 只能靠 fp32 网格路。

### 7.9.2 包线表（块宽 × 读者偏移上限 × UB 峰值；g1 从生成源逐行结算 + 我方 ubcalc 复核）

| 包 / 内层 | 块宽 NB | `Gather` 偏移上限 DD=2 / DD=3 | UB 峰值 DD=2 / DD=3 | 判定 |
|---|---|---|---|---|
| `v332`（第 140/144 炮 **8/8 Pass**） | 2048 | 16376 / **24564 B** | ~74 KB | **包线基准** |
| `v340`（第 147 炮 **507035**） | 4864 / 3840 | 38904 / **46068 B** | 164608 / 164352 B | ❌ 超 |
| `v347` fp16 稠密 | 4096 / 2944 | 32760 / 35316 B | 156352 / 146112 B | ❌ 超 |
| `v347` 继承 fp32 稠密 | 4864 / 3840 | 38904 / 46068 B | 164608 / 164352 B | ❌ 与 v340 一字不差 |
| `v346` 网格半精度（`GRID_NB`） | 2048 | 16376 / 24564 B | 100288 / 120352 B | ✅ 恰在包线 |
| **`v342`（第 148 炮）** | **2048** | **16376 / 24564 B** | **74176 (37.7%) / 92480 (47.0%)** | ✅ |
| `v348`（g1 备发） | 2048 | 16376 / 24564 B | 82368 / 104768 B（fp16 路另算） | ✅ |

⇒ **新纪律（已进 `AGENTS.md`）**：抬任何向量块宽前，先算 `(NB-1)*DD*4` 与 UB 峰值。**签名逐字同形 ≠ 资源够用。**

### 7.9.3 第 148 炮 = `v342-densenb2048`（**单一变量：只把 `NB` 改回 2048**）

- kernel md5 **`1363AE39275341E5884362D0FC10EC4F`**，93329 B，CRLF 0；门禁 `RESULT: PASS`（S6 与基线同格 `wrap-attr-global-scan-beyondclamp`）。
- 与 `v340` 的差异**只有 `GrdChunk<DD>::NB` 一行**（`#if NRC_GM_PLANE` 两支都收敛到 `enum { NB = 2048 };`），其余逐字不动。
- 靶：**c3 / c4 / c5 / c6**（四格都在 fp32 网格臂）。

**预登记判据（不许事后改口）**：
| 读数 | 结论 |
|---|---|
| 8/8 `Pass` 且 c4 落在 **450–600 µs** | 稠密扫**全额兑现**（c4 `t/tbest` 25.61× → ~1.0–1.2×）；c5 对照 ALU 地板 197 µs、`tbest` 205 µs |
| 8/8 `Pass` 但 c4/c5/c6 仍 **9–13 ms** | 跑通没变快 ⇒ 病灶在「每轮点重读 `⌈m_c/QM⌉`」或 `GatherMask` 吞吐，不是指令数 |
| 仍 **`507035`** | **块宽被排除** ⇒ 下一发 `v349` = `v340` 内层换回 v332 标量散列（保留探针 + NB=2048），二分「`GatherMask`/`CompareScalar` vs 搬运」 |
| 变 **`TLE`** | 跑通了但慢到超时 ⇒ 立刻挂 `v339-gridbail` 的摊薄门兜底 |
| c3 仍 **2000 µs 级** 而 c4/c5 大幅变快 | c3 另有病灶（`n` 刚过 2048 而 `m` 很大 ⇒ "查询多"而不是"点慢"），单独立项 |

### 7.9.4 第 149 炮（若 148 `Pass`）= g1 的 `v348-densefp16nb2048`

`v348 ⊃ v342`（同一份 fp32 稠密 `RadiusGridScan` + 一条 fp16 稠密臂），靶 **c7**（59.044 µs / 8.31×）。
**风险顺序已经理顺**：先发 `v342`，则 c3–c6 读数已落袋 ⇒ 149 即使 `RE` 也只赔掉那一发额度，
并且**立刻**知道"fp32 稠密行、fp16 稠密不行"。**反过来（先发 `v348`）一发两个未知数，禁止。**
"""
assert '## §7.9 第 147 炮读数' not in t
t = t.rstrip('\n') + '\n' + ADD
assert '\r' not in t
ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl
after = len(t.encode('utf-8'))
open(P, 'wb').write(t.encode('utf-8'))
print('QUEUE_1120.md before %d after %d delta %+d  crlf 0 ctrl 0' % (before, after, after - before))
