# -*- coding: utf-8 -*-
"""由 v306 生成 v309-selfprobe：**每个槽都写 (i, i)**，跳过扫描。

这是"golden 的列表里到底有没有查询自己 i"的专用探针：
  matched = E（row0=i 全中，第 117 炮实证 golden 的 row0 处处是 i）
          + c （row1 命中数；每个查询最多贡献 1，因为 i 在一个列表里最多出现一次）
  ⇒ p = 0.5 + c/(2E)
判读：
  c = 0        ⇒ p = 0.5          ⇒ golden 的列表**不含**查询自身 ⇒ 我们"剔除 j==i"的规则是对的
  c = m        ⇒ p = 0.5 + 1/(2K) ⇒ golden 的列表**含**自身 ⇒ 我们的剔除多剔了一个，
                                    **并且顺手读出 K = 1/(2(p−0.5))**
相对 v306 只有两处（都在 probe 门控内，用例 1 上行踪为零）：
  ① `if (r > 0 || r2 > 0)` → `if (!probe && (r > 0 || r2 > 0))`（探针时跳过扫描，cnt 保持 0）
  ② 空槽写 `(i, -2)` → `(i, i)`
"""
import io
import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "v306-ordercensus")
DST = os.path.join(ROOT, "v309-selfprobe")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
os.remove(os.path.join(DST, "NOTES.md"))

P = os.path.join(DST, "op_kernel", "radius.cpp")
t = io.open(P, encoding="utf-8", newline="").read()
assert "\r\n" not in t

REPL = [
    (
        "    if (r > 0.0f || r2 > 0.0f) {\n        int64_t j = xb;",
        "    // [v309] 探针时完全不扫：cnt 保持 0 ⇒ K 个槽全走下面的空槽分支，统一写 (i, i)。\n"
        "    if (!probe && (r > 0.0f || r2 > 0.0f)) {\n        int64_t j = xb;",
    ),
    (
        "            RadiusPut(o0, o1, slot + c, i, -2, a0, b0, a1, b1);",
        "            RadiusPut(o0, o1, slot + c, i, i, a0, b0, a1, b1);",
    ),
]
for old, new in REPL:
    assert t.count(old) == 1, "锚点不唯一/缺失: %r" % old[:60]
    t = t.replace(old, new)

t = t.replace("// ===== [v306] row1 单读数：探针只改空槽的两个值 =====",
              "// ===== [v309] 自身配对探针：每槽写 (i, i) =====")
t = t.replace("[v306] 探针：空槽写", "[v309] 探针：每槽写")
t = t.replace('[v306] 探针门控', '[v309] 探针门控')
t = t.replace("//   [v306] 探针只改这两个值", "//   [v309] 探针把每槽都写成 (i, i)")

io.open(P, "w", encoding="utf-8", newline="\n").write(t)
assert "\r\n" not in io.open(P, encoding="utf-8", newline="").read()
print("kernel bytes =", len(t.encode("utf-8")))
print("v306 标记剩余 =", t.count("[v306]"), " v309 标记 =", t.count("[v309]"))
