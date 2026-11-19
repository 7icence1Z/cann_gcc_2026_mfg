# -*- coding: utf-8 -*-
"""由 v306 生成 v307-wrapcensus：把扫描窗从"同批闭窗"换成"从 px[b] 起环绕全数组"。

相对 v306 只有两处（探针原样保留）：
  ① RadiusRunRange：seg 有效批的 xe 从 px[b+1] 改成 n（第一段变成后缀 [px[b], n)）；
  ② RadiusScanQuery：两个扫描循环外面套 pass 循环，pass 1 从 0 起到 xb（第二段 [0, px[b])）。
     xb == 0 时 pass 1 是空转 ⇒ 用例 1（seg=false）与 v273 逐位相同。
"""
import io
import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "v306-ordercensus")
DST = os.path.join(ROOT, "v307-wrapcensus")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
for junk in ("NOTES.md",):
    os.remove(os.path.join(DST, junk))

P = os.path.join(DST, "op_kernel", "radius.cpp")
t = io.open(P, encoding="utf-8", newline="").read()
assert "\r\n" not in t

REPL = [
    # ① 窗：闭窗 → 后缀
    (
        "                xe = a.px[b + 1];",
        "                xe = a.n;   // [v307] 第一段改成后缀 [px[b], n)，第二段由 pass 循环补 [0, px[b])",
    ),
    # ② 套 pass 循环（头）
    (
        "        int64_t j = xb;\n        // 4 点展开：4 条独立的 GM 读链可以并行发，压掉依赖停顿\n"
        "        for (; j + 4 <= xe; j += 4) {",
        "        int64_t j = xb;\n"
        "        // [v307] 环绕扫描：pass 0 扫第一段 [xb, xe)，pass 1 接第二段 [0, xb)。\n"
        "        //   两段共用同一个 cnt 与上限 k ⇒ 第一段收满 k 就不进第二段，没满则继续补。\n"
        "        //   xb == 0（用例 1 的 seg=false 路径）⇒ pass 1 = [0,0) 空转、pass 0 = 原路径\n"
        "        //   ⇒ 用例 1 与 v273 逐位相同（构造性安全）。\n"
        "        for (int64_t pass = 0; pass < 2 && cnt < k; ++pass) {\n"
        "        const int64_t jend = (pass == 0) ? xe : xb;\n"
        "        // 4 点展开：4 条独立的 GM 读链可以并行发，压掉依赖停顿\n"
        "        for (; j + 4 <= jend; j += 4) {",
    ),
    # ③ 两个循环的上界
    ("        for (; j < xe; ++j) {", "        for (; j < jend; ++j) {"),
    # ④ 套 pass 循环（尾）：第二段起点归零
    (
        "                    if (cnt == k) { break; }\n"
        "                }\n"
        "            }\n"
        "        }\n"
        "    }\n"
        "radius_done:",
        "                    if (cnt == k) { break; }\n"
        "                }\n"
        "            }\n"
        "        }\n"
        "            j = 0;   // [v307] 第二段从 0 起（第一段已满 k 时上面的 pass 条件直接跳出）\n"
        "        }\n"
        "    }\n"
        "radius_done:",
    ),
]
for old, new in REPL:
    assert t.count(old) == 1, "锚点不唯一/缺失: %r" % old[:70]
    t = t.replace(old, new)

# 头注释：v306 → v307
t = t.replace("// ===== [v306] row1 单读数：探针只改空槽的两个值 =====",
              "// ===== [v307] 环绕窗 + row1 单读数（探针只改空槽的两个值）=====")
t = t.replace('[v306] 探针门控', '[v307] 探针门控')
t = t.replace("[v306] 探针：空槽写", "[v307] 探针：空槽写")
t = t.replace("//   [v306] 探针只改这两个值", "//   [v307] 探针只改这两个值")

io.open(P, "w", encoding="utf-8", newline="\n").write(t)
assert "\r\n" not in io.open(P, encoding="utf-8", newline="").read()
print("kernel bytes =", len(t.encode("utf-8")))
print("v306 标记剩余 =", t.count("[v306]"), " v307 标记 =", t.count("[v307]"))
