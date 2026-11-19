# -*- coding: utf-8 -*-
"""由 v306 生成 v308-naivefull：seg 恒关 ⇒ 全数组 [0, N) 升序（朴素 numpy 语义）+ 探针。

相对 v306 只有一行：`args_.seg = (td.bx > 1u);` → `args_.seg = false;`
（这就是 v12/v169 的语义，但从来没在"写回安全"的 v273 基线上跑过 —— v273 之前的包全部会丢写。）
探针保留：空槽写 (i, -2) ⇒ p = 0.5 + r1/2，窗够宽时 f = 1，p 就是真读数（探针版 ≥ 朴素版）。
"""
import io
import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "v306-ordercensus")
DST = os.path.join(ROOT, "v308-naivefull")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
for junk in ("NOTES.md",):
    os.remove(os.path.join(DST, junk))

P = os.path.join(DST, "op_kernel", "radius.cpp")
t = io.open(P, encoding="utf-8", newline="").read()
assert "\r\n" not in t

old = "        args_.seg = (td.bx > 1u);"
new = ("        // [v308] seg 恒关 ⇒ 全数组 [0, N) 升序（= v12/v169 的朴素 numpy 语义）。\n"
       "        //   这一条从来没在「写回安全」的 v273 基线上跑过：v273 之前的包全部按查询数均分，\n"
       "        //   K 不是 8 的倍数时接缝落在 64 B 行中间 ⇒ 丢写 ⇒ 那些读数（v169 的 0.50625 等）\n"
       "        //   既不能当「全量窗被否」的证据，也不能当支持。本炮把它放到确定基线上重测。\n"
       "        args_.seg = false;")
assert t.count(old) == 1
t = t.replace(old, new)

t = t.replace("// ===== [v306] row1 单读数：探针只改空槽的两个值 =====",
              "// ===== [v308] 朴素全量扫（seg 恒关）+ 探针只改空槽的两个值 =====")
t = t.replace('[v306] 探针门控', '[v308] 探针门控')
t = t.replace("[v306] 探针：空槽写", "[v308] 探针：空槽写")
t = t.replace("//   [v306] 探针只改这两个值", "//   [v308] 探针只改这两个值")

io.open(P, "w", encoding="utf-8", newline="\n").write(t)
assert "\r\n" not in io.open(P, encoding="utf-8", newline="").read()
print("kernel bytes =", len(t.encode("utf-8")))
print("v306 标记剩余 =", t.count("[v306]"), " v308 标记 =", t.count("[v308]"))
