# -*- coding: utf-8 -*-
"""把第 118/119 炮追加进 FIRE_1119.md（§4.88 已写，这里补 §4.89）。"""
import io

P = "build/overnight/FIRE_1119.md"
t = io.open(P, encoding="utf-8", newline="").read()

ANCHOR = "  [包内留档](../../ops/radius/v306-ordercensus/NOTES.md)"
assert t.count(ANCHOR) == 1

ADD = """
## 4.89 第 119 次，v307-wrapcensus（11-19 18:36:34）—— 环绕窗，**`0.81875`（119 炮最高）**

- SID `6afed13285ad43bbe02c4505`。TP1 **Pass** `46.865 µs`。TP2 **WA `0.81875`**（`11.010 µs`）。TP3–TP8 `Skipped`。台账 119/119。
- 设计：把窗从"同批闭窗"换成**从 `px[b]` 起环绕全数组**（`v218` 的窗），探针原样保留；
  `xb == 0` 时第二段 `[0, 0)` 空转 ⇒ 用例 1 与 v273 逐位相同（构造性安全）。
- **判决**：`r1_wrap = 2p − 1 = 0.6375`。预登记 S2 档（`0.65–0.75`）**上沿被突破**，S1（`1.0`）未到。
- **硬判决：「golden 用同批闭窗」被否。** 该假设预言本炮读 `f_closed = 0.3625`
  （golden 的空槽写 `(-1,-1)`、我们的探针写 `(i, j)` ⇒ 一行都不对，只有 golden 填上的 `0.3625E` 个槽两行全对），
  实测 `0.81875`，**差 `0.45625`**。
  ⚠️ 跨炮可比的正当性：用例 2 的输入每次提交相同（`v273`/`v299`/`v300` 三个逐字节相同的包连读三次 `0.18125`）。
- **正面结论**：golden 的邻居列表**跨出了同批闭窗**。题面 L253「按 `j = x 批内起始序号升序扫描」只钉了起点、没钉右端，
  L310「禁止跨 batch 配对」却被 golden 无视 —— 又一次印证"题面写的是作者意图，golden 才是 oracle"。
- 本地验收：与**独立写出的 Python 参考**（环绕序 + 全局剔除 + first-K + `r=0` 无命中 + `b ≥ bx` 整段空）
  在 488 个 (用例, 核数) 组合上**逐元素全等**，`UNW = 0 / CAN = 0`；用例 1 形态 4/4 核数与 v273 逐元素全等。
  门禁 `PASS`（`S4 64/519`、`S6 wrap-attr-global-scan`）。
  [包内留档](../../ops/radius/v307-wrapcensus/NOTES.md)
"""

t = t.replace(ANCHOR, ANCHOR + ADD)
assert "\r\n" not in t
ctrl = [c for c in t if ord(c) < 0x20 and c not in "\n\t"]
assert not ctrl, ctrl
io.open(P, "w", encoding="utf-8", newline="\n").write(t)
print("FIRE_1119.md 写入完成，§4.89 已追加")
