# -*- coding: utf-8 -*-
"""把 REPORT.md 里的表格块还原成 {{TABLE42}} 标记，写回 REPORT_template.md（让 splice.py 幂等）。"""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
rep = (HERE / "REPORT.md").read_text(encoding="utf-8")

head = "| # | 时间 | 变体 | sid(前8) | 用例1 | 用例2 prec | p×160 | p×75 | p×2400 |"
i = rep.index(head)
j = rep.index("\n### 3.2", i)
block = rep[i:j]
assert block.count("\n") > 40, block.count("\n")
tpl = rep[:i] + "{{TABLE42}}" + rep[j:]
(HERE / "REPORT_template.md").write_text(tpl, encoding="utf-8")
print("template bytes =", len(tpl.encode("utf-8")), " table rows removed =", block.count("\n") - 1)
print("md5 REPORT.md before =", hashlib.md5(rep.encode("utf-8")).hexdigest())
