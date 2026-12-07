# -*- coding: utf-8 -*-
"""REPORT/INDEX 轻量 markdown 体检。"""
import io
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))


def lint(path):
    lines = io.open(path, encoding="utf-8", newline="").read().split("\n")
    warn = []
    for i, ln in enumerate(lines):
        st = ln.strip()
        if st.startswith(">") and i > 0:
            prev = lines[i - 1].strip()
            if prev.startswith("|") or (prev and not prev.startswith(">") and not prev.startswith("#") and len(prev) > 0 and i >= 1 and lines[i - 1].strip().startswith("|")):
                warn.append((i + 1, "blockquote 紧跟表格行（缺空行）"))
        if st.startswith("#") and i > 0:
            prev = lines[i - 1].strip()
            if prev.startswith("|"):
                warn.append((i + 1, "标题紧跟表格行（缺空行）"))
        if st.startswith("|") and i > 0:
            prev = lines[i - 1].strip()
            if prev and not prev.startswith("|"):
                warn.append((i + 1, "表格块起始（确认上一行是空行）"))
        if ln.count("**") % 2 == 1:
            warn.append((i + 1, "本行 ** 计数为奇数"))
    # 表格列数一致性
    block = []
    for i, ln in enumerate(lines + [""]):
        if ln.strip().startswith("|"):
            block.append((i + 1, ln))
        else:
            if len(block) >= 2:
                cols = {len([c for c in b.split("|")[1:-1]]) for _, b in block}
                if len(cols) > 1:
                    warn.append((block[0][0], "表格块列数不一致: %r" % sorted(cols)))
            block = []
    return warn


for f in ("REPORT.md", "INDEX.md"):
    p = os.path.join(BASE, f)
    w = lint(p)
    print("== %s : %d 条" % (f, len(w)))
    for ln, msg in w:
        print("   L%-4d %s" % (ln, msg))
