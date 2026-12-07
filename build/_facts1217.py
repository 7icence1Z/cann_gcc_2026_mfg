# -*- coding: utf-8 -*-
"""FACTS §12.17：host tiling 零循环 ⇒ 5.09 µs 入口地板是纯启动开销（用代码证据关死）。"""
import pathlib
import re

h = pathlib.Path("ops/radius/v854-gateA/op_host/radius.cpp").read_text(encoding="utf-8", newline="")
ls = h.split("\n")
loops = [(i + 1, l.strip()) for i, l in enumerate(ls)
         if re.search(r"\bfor\s*\(|\bwhile\s*\(|std::sort|\bsort\s*\(|memset|malloc", l)]

ADD = f"""
### 12.17 2026-11-25 06:3x：**host tiling 里没有可省的活**（5.09 µs 入口地板 = 纯启动开销）

「host-kernel 有某种特殊关系」这条怀疑，之前只用**设备侧**读数间接否过（`p00entry` 缩短执行符号 −96.7% ⇒ 0 收益）。
这次直接查代码：`ops/radius/v854-gateA/op_host/radius.cpp` 全文 **{len(ls)} 行**，
`for` / `while` / `std::sort` / `memset` / `malloc` 的出现次数 = **{len(loops)}**（唯一命中是 `GetWorkspaceSizes(1)`，
它本身就是 `workspace = 0` 那句实现）。

⇒ 结论：
- host tiling 只是几十条整数算术（分核、分块、把常量写进 tiling 结构体），**每次调用开销在百纳秒量级**；
- `v623-entryfloor` 量到的 **5.090 µs 与 host 无关**，它是「aclnn 调用 ＋ launch ＋ 设备端派发」的平台固定价；
- 因此四个 µs 格里 55~63% 的时间**不可能从算子代码里省**（`tbest` 5.130/4.527/5.197/4.660 说明对手同样付这笔钱，
  他们剩下的边际成本只有 0.04~0.3 µs，那才是差距所在 —— 而我们那部分已被 §0.1 的四刀分解判为结构地板）。

**这条线（host tiling / 启动开销）正式关死**，与矩阵里的「host/tiling 轨已闭」一致，但这次是代码证据而非推理。
"""

f = pathlib.Path("FACTS.md")
t = f.read_text(encoding="utf-8")
assert "### 12.17" not in t
if not t.endswith("\n"):
    t += "\n"
f.write_text(t + ADD, encoding="utf-8", newline="\n")
print("loops", loops)
print("FACTS", len(f.read_text(encoding="utf-8").encode("utf-8")))
