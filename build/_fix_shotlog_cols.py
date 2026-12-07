# -*- coding: utf-8 -*-
"""把今晚错写成「序号首列」的台账行改回归一格式：`时刻<TAB>包名<TAB>sid<TAB>读数...`。"""
import io, re

sp = r"build\shotlog.tsv"
rows = [l for l in io.open(sp, encoding="utf-8", newline="").read().split("\n") if l.strip()]
out, fixed = [], 0
for r in rows:
    c = r.split("\t")
    if len(c) >= 4 and c[0].isdigit() and re.match(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", c[1]):
        # 错格式：序号 / 时刻 / 包名 / sid / 读数
        r = "\t".join([c[1], c[2], c[3]] + c[4:])
        fixed += 1
    out.append(r)
io.open(sp, "w", encoding="utf-8", newline="").write("\n".join(out) + "\n")
print("修正 %d 行，共 %d 行" % (fixed, len(out)))
print("末 3 行：")
for r in out[-3:]:
    print("  " + r[:110])
