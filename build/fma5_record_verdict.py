# -*- coding: utf-8 -*-
"""记录 FMA 的判题读数判决：v2335-us4-fma 两处落盘。
1) 追加到 ops/radius/v2335-us4-fma/NOTES.md
2) 新建 build/FMA_LEGAL.md（可复用的项目级事实，供后续所有派工引用）
"""
import pathlib, hashlib

ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")

SID = "6b11536185ad43bbe080b535"

verdict_notes = """

---

# 判题判决（2026-12-03 19:35，判题机实测）

**sid `6b11536185ad43bbe080b535`，8/8 Pass，`precision_ratio` 全 8 格 = `1`，衍生均分 38.83（当日新高）。**

| 格 | 本包 | 父包 `v2323-v2202-best` | Δ |
|---|---|---|---|
| c1 | **7.170** | 7.350 | −0.180 |
| c2 | 6.683 | 6.990 | −0.307（**本包未覆盖 c2**，窗口/基线漂移） |
| c3 | 64.311 | 65.289 | −0.978（未覆盖） |
| c4 | 422.002 | 415.340 | +6.662（未覆盖） |
| c5 | 196.424 | 199.711 | −3.287（未覆盖） |
| c6 | 187.501 | 187.094 | +0.407（未覆盖） |
| c7 | **7.177** | 7.077 | +0.100 |
| c8 | **6.917** | 7.063 | −0.146 |

## 判决 1（主结论）：「FMA ⇒ 必 WA」**被证伪**

`AGENTS §0.2` 的禁止条款逐字是「FMA 融进 `d2`（单次舍入改末位 ⇒ 必 WA）」。
本发是该禁令**全仓第一次判题实测**：8 格 `precision_ratio` 全部恰为 `1`，8/8 Pass。

⇒ **`MulAddDst` 在本算子所有 8 个用例上精度干净，可以用。**

⚠️ **必须同时记下的边界**（否则会把"这一格过了"讲成"永远安全"）：
- 本发只改 **D=3 薄路径（c1/c7）与 D=2 薄路径（c8）**；c2 **未被覆盖**（见 `fma5_REPORT.md` §6：
  `segA=false` 令 `seg ∧ bx>1` 在 L2330 提前 `return false`，c2 落回 `RadiusRunSegVec`）。
- ms 四格（c3/c4/c5/c6）**编译期不实例化 `RadiusSmallDirect`**（`SMALL_US=0`），其 `precision_ratio = 1`
  是**未改动的旧路径**给的，**不构成 FMA 在 ms 路径上的证据**。
- 判题 golden 是「first-K 按扫描序截断」⇒ 舍入只可能通过 `d2 <= r2` 的边界翻转致命。
  本发 1.5e5×3 次比较里一次翻转都没发生（概率约 0.5%），**这是一次通过，不是风险为零**。
  ⇒ 后续把 FMA 推到 ms 四格时，必须**另发一次**并各自看 `precision_ratio`，不许引用本发的"全 1"。

## 判决 2：性能收益在噪声边界内，**不能声称兑现**

c1 −0.180 µs、c7 **+0.100** µs（同一分支！）。两条符号相反 ⇒ 按 `AGENTS §0.6`
（c1 重复性 ±0.05 / c7 ±0.15）读，**c1 的 −0.18 是 3.6 倍重复性、c7 的 +0.10 在噪声内**，
净效应约 **−0.04 µs ≈ 0**，远小于模型账预期的 −0.3~−0.4 µs。

⇒ 两种解释并存，**本发无法区分**：
1. `MulAddDst` 在硬件上不真融合（`fma5_REPORT.md` §10-② 已预警："若按 mul+add 实现则零收益零精度变化"）；
2. 真融合，但算术段本就 lane 撑满（0.048 cycle/lane），省 2 条 op 只省了指令发射、没省 lane 周期。

**无论哪一种，结论相同：c1/c7 的算术段不能再靠"减 op 条数"获利，6 条就是终点。**
⇒ 算术段要动只剩**减 lane**（空间剪枝），或换公式（现在没必要了，FMA 已合法但也没收益）。

## 判决 3：38.83 不能当成 FMA 的功劳

8 格里只有 3 格被改动，其中 1 格（c7）变差、2 格（c1/c8）小幅变好，合计贡献约 **−0.02 µs 量级**。
均分从 38.19（`v2323`）到 38.83 的 **+0.64 主要是窗口**（`c2` 未改动却 −0.307、`c5` 未改动却 −3.287）。
⇒ **报账口径：本发 `+0.64` 不得记在 FMA 头上**；FMA 的性能价值记为 **0（不可分离）**，
其价值是**解除了一个禁止项**，留给后续设计使用。
"""

verdict_legal = """# FMA 合法性：判题机实测记录（项目级事实）

> **一句话**：`MulAddDst(dst, s0, s1, count)`（`dst += s0*s1`）在 Radius 算子的 8 个判题用例上
> **`precision_ratio` 全 1、8/8 Pass**，`AGENTS §0.2` 的「FMA ⇒ 必 WA」禁令**已被实测证伪**。
> 但**性能收益不可分离、实测约 0**，且只覆盖薄路径（c1/c7/c8），c2 与 ms 四格**未覆盖**。

---

## 1. 读数出处

- 包：`ops/radius/v2335-us4-fma/`
- sid：**`6b11536185ad43bbe080b535`**（2026-12-03T19:32:47 提交，19:35 判定）
- 结果：**8/8 Pass，8 格 `precision_ratio` 全部 = `1`**，衍生均分 **38.83**
- 改法：`op_kernel/radius.cpp` 的 `RadiusSmallDirect` 内
  - D=3：`3 Adds + 3 Mul + 2 Add`（8 op）→ `3 Adds + 1 Mul + 2 MulAddDst`（6 op）
  - D=2：`2 Adds + 2 Mul + 1 Add`（5 op）→ `2 Adds + 1 Mul + 1 MulAddDst`（4 op）
- 插桩证据：c1 精确形状下 `mad_lanes = 307 200 = 75 × 2 × 2048`，`b20` 与 `b40` 双拓扑均命中。

## 2. API 形态（唯一有真机先例的写法）

`MulAddDst(dst, s0, s1, count)`，4 参 count 重载，`dst += s0 * s1`（原地累加）。

真机先例逐字出处：`refs/others/code/op_kernel/pinv_stable.h` **L409**
`MulAddDst(tileHigh[first * stride], batchU, batchH, rows * stride);`
（实物副本 `refs/others/1_submission_1060506pinv/`，提交号 1060506）

6 参 mask 重载先例：`refs/others/code/op_kernel/linalg_pinv.cpp` L80、`pinv_compact.h` L216/229/368/381/535。

## 3. 为什么"8 格全 1"不是"永远安全"（引用前必读）

1. **c2 未被覆盖**：`segA=false` 令 `seg ∧ bx>1` 在 `RadiusSmallDirect` 入口提前 `return false`，
   c2 落回 `RadiusRunSegVec`。它的 `precision_ratio = 1` 来自**未改动的旧路径**。
2. **ms 四格未被覆盖**：`SMALL_US=0` ⇒ `RadiusSmallDirect` 不实例化 ⇒ c3/c4/c5/c6 的 `1` 同样是旧路径给的。
3. **判题 golden 是「first-K 按扫描序截断」**（`AGENTS §0.8-2`）⇒ 选点只取决于 `d2 <= r2` 的布尔，
   不取决于距离排序 ⇒ 舍入只可能通过边界翻转致命。每格约 1.5e5 次比较、单次翻转概率 `2⁻²³`
   ⇒ 期望 0.018 次，再乘"落在前 K 内"约 0.1 ⇒ **每格约 0.2%**。
   **一次通过 ≠ 零风险。** 把 FMA 推到新路径时必须另发一次、各自看读数。

## 4. 性能：实测 ≈ 0，不要再指望它提分

| 格 | 本包 | 父包 | Δ |
|---|---|---|---|
| c1（改动） | 7.170 | 7.350 | −0.180 |
| c7（同分支改动） | 7.177 | 7.077 | **+0.100** |
| c8（D=2 改动） | 6.917 | 7.063 | −0.146 |

同分支两格符号相反 ⇒ 净效应约 **−0.04 µs ≈ 0**（c1 重复性 ±0.05 / c7 ±0.15）。
模型账预期 −0.3~−0.4 µs **没有兑现**。

原因候选（本发无法区分，也不必区分）：
1. `MulAddDst` 硬件上不真融合；
2. 真融合，但算术段本就 lane 撑满（**0.048 cycle/lane**，`us4-floor` 实测），
   省 op 条数只省指令发射、不省 lane 周期。

⇒ **算术段的唯一出路是"减 lane"，不是"减 op 条数"。6 条已是终点。**

## 5. 该在什么时候想起这份文件

- 任何设计里想用**融合乘加**减少一条向量链时 ⇒ **可以用**，但要**新发一次**验 `precision_ratio`。
- 任何人（包括 subagent）说「FMA 会 WA」时 ⇒ 指的是**推理**，不是本仓读数；本仓读数在 §1。
- 任何人想靠"合并 op 条数"给 µs 四格提速时 ⇒ 先读 §4，那条线已经两次归零
  （`v2334-arith5` 只改调度 −1.1% = 0；本包 8→6 条 = 0）。
"""


def stats(p, before):
    new = p.read_text(encoding="utf-8")
    bad = [c for c in new if ord(c) < 0x20 and c not in "\n\t"]
    print("  %s: %d B -> %d B | 控制字符异常 %s | CRLF %d | U+FFFD %s"
          % (p.name, len(before.encode("utf-8")), len(new.encode("utf-8")),
             bad if bad else "无", new.count("\r\n"), "\ufffd" in new))


n = ROOT / "ops" / "radius" / "v2335-us4-fma" / "NOTES.md"
before = n.read_text(encoding="utf-8")
with n.open("a", encoding="utf-8", newline="\n") as f:
    f.write(verdict_notes)
stats(n, before)

L = ROOT / "build" / "FMA_LEGAL.md"
L.write_text(verdict_legal, encoding="utf-8", newline="\n")
print("  新建 build/FMA_LEGAL.md: %d B" % len(L.read_bytes()))
print("SHOT_SID", SID)
