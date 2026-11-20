import io, os, csv, sys, subprocess

# 1) 固化硬校验工具
src = io.open("build/chk_tsv2.py", encoding="utf-8").read()
body = src.split("import io, csv", 1)[1]
tool = '''"""每炮成绩台账硬校验：build/shotlog.tsv 必须逐行三要素齐全。

用法：python tools/shots_verify.py [--quiet]
退出码：0 = 全部齐全；1 = 有炮缺 sid / 用例1 / 用例2。
台账是唯一权威表，由 python tools/shots.py table --tsv --md 生成。
"""
import io
import csv
import sys
import os

'''
body = body.replace(
    'print("\\n三要素齐全: %d / %d" % (len(full), len(rows)))',
    'quiet = "--quiet" in sys.argv\n'
    'n_bad = len(rows) - len(full)\n'
    'print("%s 台账三要素: %d / %d" % ("OK  " if n_bad == 0 else "FAIL", len(full), len(rows)))\n'
    'if n_bad:\n'
    '    for r in rows:\n'
    '        if r not in full:\n'
    '            print("  缺: %s  sid=%r case1=%r case2=%r" % (r[K[1]], r[sid_k], r[c1_k], r[c2_k]))\n'
    '    sys.exit(1)\n'
)
tool += body
io.open("tools/shots_verify.py", "w", encoding="utf-8", newline="\n").write(tool)

# 2) 纪律落地：AGENTS.md §0 台账口径追加硬要求
P = "AGENTS.md"
s = io.open(P, encoding="utf-8").read()
old = "缺 sid 的炮不计入证据。"
assert s.count(old) == 1, s.count(old)
new = old + (
    "\n>\n"
    "> **2026-11-17 13:00 起这是硬要求（用户指令）：每一炮都必须留下 S1 台（用例 1 Pass + µs）、S2 台（用例 2 precision + µs）、"
    "sid 三样，写进本地文档。机制已闭环：`tools/cannjudge.py submit` 成功后自动调 `tools/shots.py add`，由 "
    "`python tools/shots.py table --tsv --md` 从 API 回填生成 `build/shotlog.tsv` 与 `ops/radius/SHOTS.md` 的自动块；"
    "提交后用 `python tools/shots_verify.py` 校验（退出码非 0 就是有炮漏记，必须当场补）。"
    "**当前对账：27 炮三要素 27/27 齐全**；v154、v156–v162 共 8 炮在自动登记上线前就发了、没有 sid，"
    "判题 API 又不提供列表接口 ⇒ 只能单列为「不可考」，永远不能当证据用。"
)
s = s.replace(old, new)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)

# 3) LEDGER 记一笔对账 F
P2 = "ops/radius/LEDGER.md"
t = io.open(P2, encoding="utf-8").read()
t = t.rstrip() + """

## 2026-11-17 13:00 对账 F：台账硬校验上线（用户硬要求：所有提交必须记录详细成绩）

- `build/shotlog.tsv` = 唯一权威表，27 行，字段：`time(+08:00) / variant / sid / case1 / case2 / note`。
- 校验结果：**27 / 27 三要素齐全**（sid + 用例1 `Pass prec=1 …µs` + 用例2 `WA prec=… …µs`）。
- 新增硬校验：`python tools/shots_verify.py`（退出码 1 = 有炮漏记）。
- 不可考：v154、v156–v162 共 8 炮，自动登记上线前发出、无 sid，API 无列表接口 ⇒ 永久标注不可考，不得当证据。
- 早间节奏可回溯（ObjectId 前 4 字节解出）：00:30 / 01:00 / 01:31 … 相邻间隔均 ≈30 min，符合过夜硬要求。
"""
io.open(P2, "w", encoding="utf-8", newline="\n").write(t)
print("已写入 tools/shots_verify.py，并更新 AGENTS.md §0 与 LEDGER.md 对账 F")
