# -*- coding: utf-8 -*-
"""去重 build/shots_pending.tsv —— 修 fire_pkg.py 双写造成的历史重复行。

规则（保守，只删确证重复）：
  * 保留表头行（以 '#' 开头）与所有空行之外的内容；
  * 以 '\t' 切分，第 2 字段是 sid；sid 非空且此前出现过 ⇒ 删（首次出现保留）；
  * 另外，整行逐字重复也删（首次出现保留）；
  * 顺序完全保持，不做排序。

用法：
  python -X utf8 -B build/_ledger_dedupe.py            # 只报告
  python -X utf8 -B build/_ledger_dedupe.py --write    # 落盘
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.path.join(ROOT, "build", "shots_pending.tsv")


def main():
    write = "--write" in sys.argv
    with io.open(LEDGER, "r", encoding="utf-8", newline="") as f:
        raw = f.read()
    crlf = raw.count("\r\n")
    lines = raw.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]

    seen_sid = {}
    seen_line = set()
    out = []
    dropped = []
    for ln in lines:
        if ln.strip() == "":
            out.append(ln)
            continue
        if ln.startswith("#"):
            out.append(ln)
            continue
        parts = ln.split("\t")
        sid = parts[1].strip() if len(parts) > 1 else ""
        why = None
        if ln in seen_line:
            why = "整行重复"
        elif sid and sid in seen_sid:
            why = "sid 重复（首见在第 %d 行）" % seen_sid[sid]
        if why:
            dropped.append((why, ln))
            continue
        seen_line.add(ln)
        if sid:
            seen_sid[sid] = len(out) + 1
        out.append(ln)

    print("文件      = %s" % LEDGER)
    print("原始行数  = %d  (CRLF=%d)" % (len(lines), crlf))
    print("去重后    = %d" % len(out))
    print("删除      = %d" % len(dropped))
    for why, ln in dropped:
        print("  - [%s] %s" % (why, ln[:110]))

    if not write:
        print("\n（只报告。加 --write 落盘）")
        return 0
    if not dropped:
        print("\n无重复，不写。")
        return 0

    txt = "\n".join(out) + "\n"
    assert "\r\n" not in txt
    assert "\ufffd" not in txt
    ctrl = [hex(ord(c)) for c in txt if ord(c) < 0x20 and c not in "\n\t"]
    assert not ctrl, ctrl
    with io.open(LEDGER, "w", encoding="utf-8", newline="\n") as f:
        f.write(txt)
    b = len(txt.encode("utf-8"))
    print("\n已写回：%d 行、%d B、CRLF=0、无控制字符" % (len(out), b))
    return 0


if __name__ == "__main__":
    sys.exit(main())
