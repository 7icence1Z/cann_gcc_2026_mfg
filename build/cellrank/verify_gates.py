# -*- coding: utf-8 -*-
"""cellrank/verify_gates —— 逐行核实 v125/v134/v151 与 v173 的窗口表达式与剔除条件，
并对整段「CORE 语义段」做去注释归一化 diff。

目的：主控要求「不接受台账里写的」，只要 file:line 与原文。
      本脚本把四个包的 [CORE-BEGIN]..[CORE-END] 段抽出来，去 // 注释、去空行、
      去行首尾空白后做 unified diff —— 这样任何「标签相同但代码另有差异」都会被暴露。
"""
import io
import os
import difflib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HERE = os.path.dirname(os.path.abspath(__file__))

BASE = "v173-closedattrg"
PKGS = ["v125-closedglobal", "v134-closedlocal", "v151-closedby", "v115-suffixlocal"]

KEY_PATTERNS = ["xe = a.px", "xe = a.n", "xe = 0", "xb = a.px", "b < a.bx",
                "ignSame && ", "args_.seg =", "args_.ignSame =", "args_.r2 =",
                "tiling->r2 =", "const int64_t yb", "o1[slot + cnt] = j",
                "static_cast<int64_t>", "td.bx", "td.by"]


def kpath(pkg):
    return os.path.join(ROOT, "ops", "radius", pkg, "op_kernel", "radius.cpp")


def read(pkg):
    return io.open(kpath(pkg), encoding="utf-8").read().split("\n")


def core_norm(lines):
    """取 [CORE-BEGIN]..[CORE-END]，去注释、去空行、归一化空白。"""
    out, on = [], False
    for ln in lines:
        if "[CORE-BEGIN]" in ln:
            on = True
            continue
        if "[CORE-END]" in ln:
            break
        if not on:
            continue
        s = ln.split("//")[0].rstrip()
        if not s.strip():
            continue
        out.append(s.strip())
    return out


def main():
    lines_out = []
    lines_out.append("# 语义核心逐行核实（v125 / v134 / v151 vs v173）\n")
    lines_out.append("生成：`python build/cellrank/verify_gates.py`  \n")
    lines_out.append("方法：抽取每个包 `[CORE-BEGIN]..[CORE-END]` 段，去 `//` 注释与空行后做 unified diff。  \n")
    lines_out.append("**任何「标签相同但代码另有差异」都会在这里现形。**\n")

    # ---- 关键字行号表 ----
    lines_out.append("\n## A 关键语义行的 file:line 与原文\n")
    for pkg in [BASE] + PKGS:
        L = read(pkg)
        lines_out.append("\n### `ops/radius/%s/op_kernel/radius.cpp`\n\n" % pkg)
        lines_out.append("```\n")
        for i, ln in enumerate(L, 1):
            if any(p in ln for p in KEY_PATTERNS):
                lines_out.append("L%-4d %s\n" % (i, ln.rstrip()))
        lines_out.append("```\n")

    # ---- 去注释 diff ----
    lines_out.append("\n## B 去注释归一化 diff（对 v173）\n")
    base = core_norm(read(BASE))
    lines_out.append("\n基线 `%s` 的 CORE 段归一化后共 **%d** 行。\n" % (BASE, len(base)))
    for pkg in PKGS:
        cur = core_norm(read(pkg))
        d = list(difflib.unified_diff(base, cur, fromfile=BASE, tofile=pkg, lineterm="", n=1))
        lines_out.append("\n### `%s`（%d 行）\n\n" % (pkg, len(cur)))
        if not d:
            lines_out.append("**与 v173 的 CORE 段去注释后完全一致（0 行差异）。**\n")
            continue
        lines_out.append("```diff\n")
        for ln in d:
            lines_out.append(ln + "\n")
        lines_out.append("```\n")

    txt = "".join(lines_out)
    out = os.path.join(HERE, "verify_gates.md")
    io.open(out, "w", encoding="utf-8", newline="\n").write(txt)
    print(txt)
    print("\n[wrote] %s" % out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
