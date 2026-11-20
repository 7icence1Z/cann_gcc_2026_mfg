# -*- coding: utf-8 -*-
"""扫描 ops/radius/v*/op_kernel/radius.cpp，按三个语义维自动分类：
   ① 窗：是否 closed（把 xe 赋成 px[b+1]）
   ② 剔除：global `j == i` / batch-local `(j-xb)==(i-yb)`
   ③ row1 坐标系：全局 `j` / 批内 `j-xb`
只读。用于回答"哪些包是照题面的忠实实现（closed + 全局号 + 全局剔除 + 扫描序前 K）"。
"""
import os
import re
import sys

ROOT = r"D:\cann_gcc_2026_mfg"
OPS = os.path.join(ROOT, "ops", "radius")
OUT = os.path.join(ROOT, "build", "v173bug", "closed_pkgs.tsv")

RE_CLOSED = re.compile(r"xe\s*=\s*a\.px\[b\s*\+\s*1\]|right\s*=\s*px\[batch\s*\+\s*1\]")
RE_PREFIX = re.compile(r"xe\s*=\s*a\.px\[b\s*\+\s*1\]\s*\)?\s*//.*前缀|前缀窗")
RE_EXCL_G = re.compile(r"\(j\s*\+\s*\d\)\s*==\s*i|!\(ignSame && j\s*==\s*i\)")
RE_EXCL_L = re.compile(r"\(j\s*\+\s*\d\)\s*-\s*xb\)\s*==\s*\(i\s*-\s*yb\)")
RE_ROW1_G = re.compile(r"o1\[slot \+ cnt\]\s*=\s*j\s*\+\s*\d;|referenceRow\[offset \+ count\]\s*=\s*j;")
RE_ROW1_L = re.compile(r"o1\[slot \+ cnt\]\s*=\s*j\s*\+\s*\d\s*-\s*xb|referenceRow\[offset \+ count\]\s*=\s*j\s*-\s*left")


def main():
    rows = []
    for d in sorted(os.listdir(OPS)):
        p = os.path.join(OPS, d, "op_kernel", "radius.cpp")
        if not os.path.isfile(p):
            continue
        src = open(p, encoding="utf-8", errors="replace").read()
        lines = src.splitlines()
        closed = bool(RE_CLOSED.search(src))
        if not closed:
            continue
        prefix = bool(RE_PREFIX.search(src))
        eg = bool(RE_EXCL_G.search(src))
        el = bool(RE_EXCL_L.search(src))
        r1g = bool(RE_ROW1_G.search(src))
        r1l = bool(RE_ROW1_L.search(src))
        # 找 closed 那行行号
        ln = 0
        for i, t in enumerate(lines, 1):
            if RE_CLOSED.search(t):
                ln = i
                break
        excl = "global" if eg and not el else ("local" if el and not eg else
                                              ("both/mixed" if eg and el else "none/?"))
        row1 = "global" if r1g and not r1l else ("local" if r1l and not r1g else
                                                ("both/mixed" if r1g and r1l else "none/?"))
        faithful = (excl == "global" and row1 == "global" and not prefix)
        rows.append((d, ln, "closed", "prefix" if prefix else "closed",
                     excl, row1, "YES" if faithful else "no"))
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("pkg\txe_line\twindow\twindow_kind\texcl\trow1\tfaithful_spec\n")
        for r in rows:
            f.write("\t".join(str(x) for x in r) + "\n")
    print("闭窗包 = %d 个；其中忠实实现（closed + row1 全局 + 全局剔除 j==i）= %d 个"
          % (len(rows), sum(1 for r in rows if r[6] == "YES")))
    print()
    print("%-26s %-6s %-8s %-14s %-10s %s" % ("pkg", "xe@L", "kind", "excl", "row1", "faithful"))
    for r in rows:
        print("%-26s %-6s %-8s %-14s %-10s %s" % (r[0], r[1], r[3], r[4], r[5], r[6]))


if __name__ == "__main__":
    main()
