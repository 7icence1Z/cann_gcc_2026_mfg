# -*- coding: utf-8 -*-
"""更正 v2350-qvs4/NOTES.md §4 第 2 条的 c8 "双喂" 误读。"""
import io, os, sys

P = "ops/radius/v2350-qvs4/NOTES.md"
ADD = """
---

# 🔴 更正（2026-12-03 22:3x，lead 写）：**§4 第 2 条的 "c8 双喂" 是误读，本包据此推出的收益全部作废**

## 撤回什么

`§4 第 2 条` 原文：「`c8 有 2 倍反常：gmsk=83 而 m=43 ⇒ 每核 4.15 次而非 m/bn≈2.15。bx==1 ∧ by>1 的查询被喂了两遍 RadiusSmallDirect`」。

**读数是对的（`gmsk=83`、`83/20=4.15`），解释是错的。** 由此推出的
「修掉双喂 ⇒ c8 机身减半 ⇒ 6.917 → 5.6~5.9 µs ⇒ 均分 +2.5~+2.9」**整笔作废，不许再引用。**

## 真因（`qvsbuild` 三处实测 + 行号，`ops/radius/v2351-c8by2/BLOCKED.md` §1–§5）

`gmsk = Σnq + 2·bn`，**逐格闭合**：

| 场景 | `bn` | `by` | `Σnq` | `m` | `gmsk` | `gmsk − Σnq` |
|---|---|---|---|---|---|---|
| c8 | 20 | 2 | **43** | 43 | **83** | +40 = 2·20 |
| c8 | 20 | **1** | **43** | 43 | **83** | +40 = 2·20 |
| c8 | 40 | 2 | **43** | 43 | **123** | +80 = 2·40 |
| c8 | 40 | **1** | **43** | 43 | **123** | +80 = 2·40 |
| c1like | 20/40 | 1 | 75 | 75 | **75** | **0** |
| c7like | 20/40 | 1 | 77 | 77 | **77** | **0** |

- **`Σnq == m` 在两档拓扑下都成立**（43 / 75 / 77）⇒ **每条查询恰好被喂一次，没有双喂。**
- **`by=2` 与 `by=1` 连 `outsum` 都逐位相同** ⇒ **`by` 在这条路径上零影响。**
- 机制：`ops/radius/v2335-us4-fma/op_kernel/radius.cpp` **L2519–2531**
  ```
  2519  // ===== [v2006 · 动作 4] 解交错：DD == 2 走 GatherMask，DD == 3 原样保留 Gather =====
  2526  GatherMask(c0.ReinterpretCast<int32_t>(), rawI, pmsk..., true, nacnt, {1,1,0,0}, rsv);
  2529  GatherMask(c1.ReinterpretCast<int32_t>(), rawI, pmsk[nwtot]..., true, nacnt, {1,1,0,0}, rsv);
  ```
  这**两条是按块发生的解交织**，固定 2 条、与查询数无关。**D=3 做同一件事用的是 `Gather`（L2554–2555），不计入 `gmsk` 口径**
  ⇒ 同样的每核 2 次成本在 c1/c7 上隐形、只在 c8（`D == 2`）上显形。

## 量级

2 × 84.7 cycle ≈ **170 cycle/核**，20 块整格 ≈ **0.09 µs**，占 c8 的 6.917 µs 的 **1.3 %**，
删干净也只值均分 **≈ +0.02**，**远低于 +0.5 的发炮门槛。这条线关闭。**

## 对 §4 第 1 条的处置

`§4 第 1 条`（「c2 从不进 `RadiusSmallDirect`」）**仍然成立，保留**。lead 已独立用源码复核：

```
L5725  args_.seg = (td.bx > 1u) || (td.by > 1u);
L2327  const bool segA = false;    // [v2323]
L2330  if (!((!a.seg) || (a.bx == 1) || segA) || n < 64 || n > 2048 || ...) return false;
```

c2 是 `bx > 1` ⇒ `a.seg == true`、`a.bx == 1` 为假、`segA == false` ⇒ **门必然失败，c2 从不进薄路径**（`qvsbuild` 的 `CALL rr` 60 次全部 `r=0` 也印证了这一点）。
c8 是 `bx == 1 ∧ by > 1` ⇒ `a.bx == 1` 为真 ⇒ **门放行，c8 确实进薄路径。**

## ⇒ 唯一还站得住的结论

`§4` 那两条里，**第 1 条（c2 不进薄路径）成立，第 2 条（c8 双喂）作废。**
本包对 `qvs` 族的死刑判决（32 B 对齐死结，见 `BLOCKED.md`）**不受此更正影响**，独立成立。
"""

raw = io.open(P, "rb").read()
if b"\r\n" in raw:
    sys.exit("REFUSE CRLF")
txt = raw.decode("utf-8")
if "lead 写" in txt:
    print("[skip] already corrected")
else:
    new = txt.rstrip("\n") + "\n" + ADD
    if "\ufffd" in new:
        sys.exit("REFUSE fffd")
    io.open(P, "w", encoding="utf-8", newline="\n").write(new)
    print("[ok] %s %d -> %d" % (P, len(raw), len(new.encode("utf-8"))))
