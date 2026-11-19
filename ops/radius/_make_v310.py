# -*- coding: utf-8 -*-
"""由 v307 生成 v310-batchlocal：**批内段 [px[b],px[b+1]) 写局部号 j-px[b]，其余写全局号 j**。

为什么是这个候选（第 118/119 炮读数的结构性推论）：
  v307 的列表 = [批内命中 ++ [px[b+1],n) 命中 ++ [0,px[b]) 命中]，实测 r1_wrap = 0.6375 = 1 − f_closed 精确。
  而 r1_closed = 0（第 118 炮 v306 精确 0.5）⇒ 前 c_i 槽（c_i = 我批内命中数）逐槽全错，
  第 c_i 槽往后逐槽全对（每槽贡献 ≤1，总和 = 槽数 ⇒ 必须全对）。
  ⇒ golden 的列表 = [c_i 个"长度恰好等于我批命中数、值全不对"的元素] ++ [批外全部命中，全局升序]。
  「长度恰好 c_i」排除换窗口；「一个不动点都没有」排除同集合换排列（长度 c 的随机排列平均 1 个不动点）。
  ⇒ 只剩「同一批点换坐标系」：批内段写批内局部号，批外段仍写全局号。

相对 v307 的改动（全部在探针口内，非探针路径逐位等于 v307）：
  ① `RadiusScanQuery` 增加实参 xbe = px[b+1]（本批真右端；xe 已被 v307 改成 n）
  ② 5 处 `RadiusPut` 的 row1 = `j - (((j) < xbe) ? off : 0)`，off = (pass==0 && probe) ? xb : 0
  ③ pass 1 的 off 恒 0 ⇒ 回绕段天然写全局号

用例 1 构造性安全：bx₁ = 1 ⇒ xb = 0 ⇒ off ≡ 0 ⇒ 输出与 v273 逐位相同；pass 1 = [0,0) 空转。
"""
import io
import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "v307-wrapcensus")
DST = os.path.join(ROOT, "v310-batchlocal")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
os.remove(os.path.join(DST, "NOTES.md"))

P = os.path.join(DST, "op_kernel", "radius.cpp")
t = io.open(P, encoding="utf-8", newline="").read()
assert "\r\n" not in t

REPL = [
    # ① 扫描函数多一个实参 xbe
    (
        "                                       bool probe = false) {",
        "                                       int64_t xbe = 0, bool probe = false) {",
    ),
    # ② off 常量 + 逐元素（只在批内段生效）
    (
        "        const int64_t jend = (pass == 0) ? xe : xb;\n",
        "        const int64_t jend = (pass == 0) ? xe : xb;\n"
        "        // [v310] 只把**批内段** [xb, xbe) 的 row1 换成批内局部号；批外段与回绕段仍是全局号。\n"
        "        //   probe 门控 ⇒ 非探针路径（用例 1 / hostsim 门禁）逐位等于 v307。\n"
        "        const int64_t off = (pass == 0 && probe) ? xb : 0;\n",
    ),
    (
        "                    RadiusPut(o0, o1, slot + cnt, i, j + 0, a0, b0, a1, b1);",
        "                    RadiusPut(o0, o1, slot + cnt, i,\n"
        "                              j + 0 - (((j + 0) < xbe) ? off : 0), a0, b0, a1, b1);",
    ),
    (
        "                    RadiusPut(o0, o1, slot + cnt, i, j + 1, a0, b0, a1, b1);",
        "                    RadiusPut(o0, o1, slot + cnt, i,\n"
        "                              j + 1 - (((j + 1) < xbe) ? off : 0), a0, b0, a1, b1);",
    ),
    (
        "                    RadiusPut(o0, o1, slot + cnt, i, j + 2, a0, b0, a1, b1);",
        "                    RadiusPut(o0, o1, slot + cnt, i,\n"
        "                              j + 2 - (((j + 2) < xbe) ? off : 0), a0, b0, a1, b1);",
    ),
    (
        "                    RadiusPut(o0, o1, slot + cnt, i, j + 3, a0, b0, a1, b1);",
        "                    RadiusPut(o0, o1, slot + cnt, i,\n"
        "                              j + 3 - (((j + 3) < xbe) ? off : 0), a0, b0, a1, b1);",
    ),
    (
        "                    RadiusPut(o0, o1, slot + cnt, i, j, a0, b0, a1, b1);",
        "                    RadiusPut(o0, o1, slot + cnt, i,\n"
        "                              j - ((j < xbe) ? off : 0), a0, b0, a1, b1);",
    ),
    # ③ 调用侧：声明 xbe、在 seg 分支里取 px[b+1]、传给扫描函数
    (
        "        int64_t xb = 0;\n        int64_t xe = a.n;\n",
        "        int64_t xb = 0;\n        int64_t xe = a.n;\n"
        "        int64_t xbe = 0;   // [v310] 本批真右端（xe 已被 v307 改成 n，这里留住 px[b+1]）\n",
    ),
    (
        "                xe = a.n;   // [v307] 第一段改成后缀 [px[b], n)，第二段由 pass 循环补 [0, px[b])",
        "                xe = a.n;   // [v307] 第一段改成后缀 [px[b], n)，第二段由 pass 循环补 [0, px[b])\n"
        "                xbe = a.px[b + 1];   // [v310] 批内段的右端（只有 [xb, xbe) 写局部号）",
    ),
    (
        "                                  a0, b0, a1, b1, a.probe);",
        "                                  a0, b0, a1, b1, xbe, a.probe);",
    ),
]
for old, new in REPL:
    assert t.count(old) == 1, "锚点不唯一/缺失: %r" % old[:70]
    t = t.replace(old, new)

# 标记改写（注释里的 v307 → v310）
t = t.replace("// [v307] 环绕扫描：pass 0 扫第一段 [xb, xe)，pass 1 接第二段 [0, xb)。",
              "// [v310] 环绕扫描（同 v307）：pass 0 扫 [xb, n)，pass 1 接 [0, xb)。")
t = t.replace("            j = 0;   // [v307] 第二段从 0 起（第一段已满 k 时上面的 pass 条件直接跳出）",
              "            j = 0;   // [v310] 第二段从 0 起（第一段已满 k 时上面的 pass 条件直接跳出）")
t = t.replace("    //   [v307] 探针只改这两个值：空槽写 (i, -2)。",
              "    //   [v310] 探针只改这两个值：空槽写 (i, -2)。")

io.open(P, "w", encoding="utf-8", newline="\n").write(t)
assert "\r\n" not in io.open(P, encoding="utf-8", newline="").read()
print("kernel bytes =", len(t.encode("utf-8")))
print("v307 标记剩余 =", t.count("[v307]"), " v310 标记 =", t.count("[v310]"))
print("xbe 出现 =", t.count("xbe"), " off 出现 =", t.count("off"))
