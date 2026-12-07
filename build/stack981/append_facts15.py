# -*- coding: utf-8 -*-
"""Append FACTS.md section 15 (v982 / v983 两发读数，均为负结果) and patch AGENTS §0.5 item 2."""
import io

FACTS_ADD = """
# 15. 2026-11-25 14:2x / 14:5x 两发读数：`v982-tabpair` 与 `v983-kt` **都是零**

> 两发合计消耗 2 发额度，换来 **三条待发线判死**。全部 8/8 Pass、precision 全 1，无编译错、无 RE/WA。
> 同一个 `tbest` 快照（5.130 / 4.527 / 32.367 / 85.356 / 67.390 / 38.860 / 5.197 / 4.660）下算的衍生均分。

| 包 | c1 | c2 | c3 | c4 | c5 | c6 | c7 | c8 | 均分 |
|---|---|---|---|---|---|---|---|---|---|
| `v940-c2vec`（**在榜**） | 8.850 | 7.240 | 69.754 | 584.988 | 266.638 | 385.774 | 8.983 | 7.297 | **33.60** |
| `v982-tabpair`（14:2x） | 8.730 | 7.627 | 68.591 | 585.741 | 262.725 | 392.158 | 9.123 | 7.510 | 33.14 |
| `v983-kt`（14:5x） | 8.720 | 7.487 | 67.768 | 589.032 | 265.035 | 393.550 | 9.190 | 7.597 | 33.17 |

## 15.1 `v982-tabpair`（造表 float 向量化 ⊗ Exact 双链交错）= **−0.45**

拼接在字节层可证明正交（双向 3-way merge byte-identical），五门全绿，所以读数**可干净归因到两条机制**：

- **造表 float 向量化（A，`v981`/`v971`/`v980` 全族）判死**：预登记要 c1/c8 ≥0.25 ∧ c7 ≥0.30 ∧ c2 ≥0.30 µs **全降**；
  实测 c1 **−0.120**、c7 **+0.140**、c8 **+0.213**、c2 **+0.387**（最差）。
  ⇒ 与 `AGENTS §0.5` 第 1 条「造表向量化 4/4 RE、那个位置有毒」**完全一致**；
  ⇒ `free-small` 的「因为 `RadiusRunSegVecF32` 每批调一次 `RadiusGridScan`，c2 也是受益格」被**反证**（c2 反而最差）。
- **`RadiusCellExact` 双链交错（B，`v887`）判死**：预登记 c4 ≤570 ∧ c5 ≤260；实测 c4 **585.741（+0.13%，零）**、c5 **262.725（−1.47%）**。
  配合 `v886`（同段多跑一遍 ⇒ c4 +20.4% ⇒ 该算术段占 c4 ≈20.5%）：**段本身花钱，但它是「指令发射/吞吐」受限，不是依赖延迟受限**
  ⇒ 2 链交错只能吃到 1.5%，`放 3~4 链` 的下界也一起没了。**「多链交错」整族关闭。**
- 附带的**正**读数：c3 −1.163 µs（−1.7%）、c5 −3.913 µs（−1.5%）—— 又一次是 **+5 032 B 布局搬动**的正效应（`v940` 同类现象）。
  **负**读数：c2 +5.4%、c8 +2.9%、c6 +1.7% —— **字节税在 µs 格与 c6 上这次吃掉了两机制的收益**。

## 15.2 `v983-kt`（`ASCENDC_TPL_AIV_ONLY`）= **−0.42**，通道判死

**内核与 `v982` 逐字节相同**（md5 `0D4312D48AC29782C3A1D51BC3DD1B5A`），唯一变量 = `tiling_key_radius.h` +59 B 那一行
⇒ 差值是**纯粹的核类型效应**，这是本仓最干净的一次单变量 A/B：

| 格 | c1 | c2 | c3 | c4 | c5 | c6 | c7 | c8 |
|---|---|---|---|---|---|---|---|---|
| Δµs（v983 − v982） | **−0.010** | −0.140 | −0.823 | +3.291 | +2.310 | +1.392 | **+0.067** | **+0.087** |
| 该格重复性 | ±0.05 | ±0.18 | ±0.15 | ±6.0 | ±3.0 | ±4.0 | ±0.15 | ±0.05 |

预登记判据是「c1/c7/c8 **三格同向**省 ≥0.25 µs」⇒ **三格全在噪声内，不成立**。
**结论：判题机上「空 Cube 核的头开销」≈ 0**，最可能解释是**纯 Vector 算子的自动识别本来就已经选中了 AIV-only**
（或该头开销 <0.05 µs）。⇒ 官方 §4(f) 那条「纯 Vector 被 1:2 混合下发、白起 Cube 核」**在我们这份内核上不生效**。

⚠️ c3 又 −1.2%（`v940` 69.754 → `v982` 68.591 → `v983` 67.768，两发单调），但 `v983`/`v982` 内核相同，
无法与窗口/布局分离，**不许记成 AIV_ONLY 的功劳**。

## 15.3 由此关闭的线（**不许再花额度**）

1. **发射侧全部关闭**：blockDim 四扫（20 最优）、`p00entry`、单枚举编译、`KERNEL_TASK_TYPE_DEFAULT` 死门、**以及 `AIV_ONLY`**。
   ⇒ **µs 四格的 1.6~1.8× 差距 100% 在机身**（每查询 ≈1240 cycle），与发射无关。
2. **造表向量化全族**（int32 4/4 RE ＋ float 域 `v971`/`v981`/`v982`）关闭。
3. **Exact 多链交错全族**（`v887`/`v982`）关闭。
4. 待发队列里由上面三条派生而作废的：`v981-tabfloatfix`、`v970-tplkt`、`v887-chain2x` —— **不要再发**。

## 15.4 剩下的唯一活口

`c4` 的 6.90× / `c5` 的 3.93× 的差距**结构上**只剩两处没被读数否掉（`build/ms-gap/REPORT.md`）：
① 每查询 **1030 cycle 的残余**（占 52%，只可能是 L1578–1582 的 `DataCopyPad` 对 或 `ids.GetValue(j)` 逐命中 V→S 链，**两者都没单独定价过**）；
② **换族**（query 维向量化 `nq=4` 只值 −11%，必须叠加空间重排/CSR 才有量级）。
"""

HDR = "# 15. 2026-11-25 14:2x / 14:5x 两发读数"

p = "FACTS.md"
s = io.open(p, encoding="utf-8", newline="").read()
if HDR in s:
    print("[FACTS] section 15 already present, skip")
else:
    if not s.endswith("\n"):
        s += "\n"
    with io.open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(s + FACTS_ADD)
    s = io.open(p, encoding="utf-8", newline="").read()
    print("[FACTS] %d B / %d lines  CRLF=%d  ctrl=%r"
          % (len(s.encode()), s.count("\n"), s.count("\r\n"),
             sorted({hex(ord(c)) for c in s if ord(c) < 32 and c not in "\n\t"})))

# --- AGENTS.md §0.5 item 2: append the launch-side closure ---
A = "AGENTS.md"
t = io.open(A, encoding="utf-8", newline="").read()
OLD = ("单枚举编译（`v385-onekey`，`.o` −48.5%）= **−0.70 分**；blockDim 四扫（16/20/24/48 块，48 块 ⇒ 21.50 µs）。")
NEW = (OLD + "\n   **🟢 2026-11-25 补：`AIV_ONLY` 也是零** —— `v983-kt` 的内核与 `v982` **逐字节相同**、只给 `tiling_key` 加"
       " `ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY)`（+59 B），判题 **8/8 Pass** 但 c1 −0.01 / c7 +0.07 / c8 +0.09 µs"
       " **全在噪声内** ⇒ 判题机上「空 Cube 核头开销」≈0（自动识别本来就已经选了 AIV-only）。"
       "⇒ **发射侧杠杆至此全部测完并关闭**；µs 四格的 1.6~1.8× 100% 在机身。详见 `FACTS.md` §15。")
if NEW in t:
    print("[AGENTS] launch-side clause already present, skip")
elif OLD not in t:
    print("[AGENTS] !! anchor not found, NOT modified")
else:
    t = t.replace(OLD, NEW, 1)
    with io.open(A, "w", encoding="utf-8", newline="\n") as f:
        f.write(t)
    t = io.open(A, encoding="utf-8", newline="").read()
    print("[AGENTS] %d B / %d lines  CRLF=%d  ctrl=%r"
          % (len(t.encode()), t.count("\n"), t.count("\r\n"),
             sorted({hex(ord(c)) for c in t if ord(c) < 32 and c not in "\n\t"})))
