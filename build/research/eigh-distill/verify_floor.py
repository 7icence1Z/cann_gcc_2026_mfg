# -*- coding: utf-8 -*-
"""FLOOR.md 体检：字节/行/CRLF/控制符/外文字母/表格/代码围栏。只读。"""
import io
import re
import unicodedata

P = r"D:\cann_gcc_2026_mfg\build\research\eigh-distill\FLOOR.md"
Q = r"D:\cann_gcc_2026_mfg\build\research\eigh-distill\REPORT.md"

def check(path, name, out):
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-8")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    crlf = raw.count(b"\r\n")
    ctrl = [c for c in text if ord(c) < 0x20 and c not in "\n\t"]
    # 外文字母：西里尔/希腊/日文假名/谚文
    foreign = {}
    for ch in text:
        o = ord(ch)
        if 0x0400 <= o <= 0x04FF:
            foreign["cyrillic"] = foreign.get("cyrillic", 0) + 1
        elif 0x0370 <= o <= 0x03FF:
            foreign["greek"] = foreign.get("greek", 0) + 1
        elif 0x3040 <= o <= 0x30FF:
            foreign["kana"] = foreign.get("kana", 0) + 1
        elif 0xAC00 <= o <= 0xD7AF:
            foreign["hangul"] = foreign.get("hangul", 0) + 1
    fences = len(re.findall(r"^\s*```", text, re.M))
    tbl = len([l for l in lines if l.startswith("|")])
    heads = [l for l in lines if l.startswith("#")]
    lens = [len(l) for l in lines]
    longl = [(i + 1, n) for i, n in enumerate(lens) if n > 220]
    out.append("=== %s ===" % name)
    out.append("bytes=%d lines=%d crlf=%d ctrl=%s" % (len(raw), len(lines), crlf, "[]" if not ctrl else ctrl))
    out.append("foreign=%s" % (foreign if foreign else "{}"))
    out.append("fences=%d (even=%s) table_rows=%d headings=%d" % (fences, fences % 2 == 0, tbl, len(heads)))
    out.append("longlines(>220)=%s" % (longl if longl else "[]"))
    out.append("maxlinelen=%d" % (max(lens) if lens else 0))
    out.append("")
    return len(raw), len(lines), crlf, ctrl, foreign


def main():
    out = []
    ok = True
    for path, name in ((P, "FLOOR.md"), (Q, "REPORT.md")):
        _, _, crlf, ctrl, foreign = check(path, name, out)
        if crlf or ctrl or foreign:
            ok = False
    # 交叉引用检查
    with io.open(P, encoding="utf-8") as f:
        floor = f.read()
    with io.open(Q, encoding="utf-8") as f:
        rep = f.read()
    out.append("=== 交叉引用 ===")
    out.append("FLOOR 提 REPORT.md 次数 = %d" % floor.count("REPORT.md"))
    out.append("REPORT 提 FLOOR.md 次数 = %d" % rep.count("FLOOR.md"))
    # 必备数字
    must = ["13.283", "10.893", "3.6 ~ 4.1", "5.18", "7.09", "29.70", "30.83", "0.77", "1.87",
            "3.85", "44 B", "P = 1", "12.280", "11.507", "441.317", "38.281"]
    out.append("=== 关键数字齐全性 ===")
    miss = [m for m in must if m not in floor]
    out.append("missing=%s" % (miss if miss else "[]"))
    with io.open(r"D:\cann_gcc_2026_mfg\build\research\eigh-distill\verify_floor_out.txt", "w",
                 encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    print("WROTE")


main()
