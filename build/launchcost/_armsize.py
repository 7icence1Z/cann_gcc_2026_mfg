# -*- coding: utf-8 -*-
"""_armsize.py —— 逐臂量「源码代码字节」（去注释 + 去空白），并列出每个顶层函数的区间。

口径与 build/cb01/root/_codesize.py 完全一致（复用它的 strip_comments），
只统计 op_kernel/radius.cpp。输出：
  1) 顶层函数定义清单：行号区间 / 名字 / 代码字节
  2) 总量对账（Σ 顶层 == 全文件 code 字节 - 头文件/宏块部分）
  3) 每个名字被哪些模板实参调用（`Name<...>(` 的出现次数）

用法: python -B build/launchcost/_armsize.py [包名]   (默认 v2474-t4tab)
"""
import io
import os
import re
import sys
import hashlib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "cb01", "root"))
from _codesize import strip_comments  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAD = os.path.join(ROOT, "ops", "radius")

# 顶层定义：`__aicore__ ... name(`；先把 `__attribute__((...))` 等长掩成空格再找，
# 否则 `__attribute__((noinline)) bool RadiusGridScan(` 会被误认成名为 `__attribute__` 的函数。
ATTR_RE = re.compile(r"__attribute__\s*\(\([^)]*\)\)")
DEF_RE = re.compile(r"__aicore__[^\n;{}]{0,400}?([A-Za-z_]\w*)\s*\(")


def mask_attrs(s):
    def rep(m):
        return " " * (m.end() - m.start())
    return ATTR_RE.sub(rep, s)


def code_len(s):
    return len("".join(ch for ch in s if not ch.isspace()).encode("utf-8"))


def main(argv):
    pkg = argv[1] if len(argv) > 1 else "v2474-t4tab"
    path = os.path.join(RAD, pkg, "op_kernel", "radius.cpp")
    raw = open(path, "rb").read()
    txt = raw.decode("utf-8", errors="replace")
    md5 = hashlib.md5(raw).hexdigest().upper()
    stripped, unclosed = strip_comments(txt)
    total_code = code_len(stripped)

    lines = stripped.split("\n")
    masked = mask_attrs(stripped)
    mlines = masked.split("\n")
    # 保留行号映射：strip_comments 保留换行符，行号与原文一致
    defs = []
    for i, ln in enumerate(mlines):
        m = DEF_RE.search(ln)
        if m:
            nm = m.group(1)
            if nm in ("if", "for", "while", "return", "sizeof", "void", "bool", "int"):
                continue
            defs.append({"line": i + 1, "name": nm})
    # 区间 = 到下一个定义的**前一行**（保守：宏块/注释块夹在中间时也算进上一个定义，
    # 但本文件的顶层结构是「定义 → 定义」，误差只在函数间注释带，已在报告里写明）
    for k, d in enumerate(defs):
        end = defs[k + 1]["line"] - 1 if k + 1 < len(defs) else len(lines)
        d["end"] = end
        d["code"] = code_len("\n".join(lines[d["line"] - 1:d["end"]]))
    defs[-1]["end"] = len(lines)

    print("=" * 100)
    print("文件: ops/radius/%s/op_kernel/radius.cpp" % pkg)
    print("源码 raw = %d B   md5 = %s   行数 = %d" % (len(raw), md5, txt.count("\n") + 1))
    print("全文件「代码字节」(去注释去空白) = %d B   code/raw = %.3f   unclosed=%s"
          % (total_code, total_code / len(raw), unclosed))
    print("=" * 100)
    print("%-6s %-6s %-9s %s" % ("L_from", "L_to", "code_B", "name"))
    s = 0
    for d in defs:
        s += d["code"]
        print("%-6d %-6d %-9d %s" % (d["line"], d["end"], d["code"], d["name"]))
    print("-" * 100)
    print("Σ 顶层区间 = %d B  (差 %+d B 归头文件#include/宏块)" % (s, total_code - s))

    # 显式区间：--span A:B [--span C:D ...]，用于量「一个臂的完整区间」（含宏/注释/嵌套定义）
    spans = [a.split(":") for a in argv if ":" in a and a.split(":")[0].isdigit()]
    if spans:
        print("\n=== 显式区间（含区间内全部内容，去注释去空白）===")
        tot = 0
        for a, b in spans:
            a, b = int(a), int(b)
            c = code_len("\n".join(lines[a - 1:b]))
            tot += c
            print("L%-5d-L%-5d  %7d B" % (a, b, c))
        print("Σ = %d B" % tot)

    # 实参清单：每个臂被哪些模板实参调用
    print("\n=== 调用点模板实参（用于数「真实例数」）===")
    names = sorted(set(d["name"] for d in defs))
    for n in names:
        pat = re.compile(re.escape(n) + r"\s*<([^;()]*?)>\s*\(")
        args = {}
        for m in pat.finditer(stripped):
            a = " ".join(m.group(1).split())
            args[a] = args.get(a, 0) + 1
        if args:
            print("%-26s %s" % (n, "; ".join("%s ×%d" % (k, v) for k, v in sorted(args.items()))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
