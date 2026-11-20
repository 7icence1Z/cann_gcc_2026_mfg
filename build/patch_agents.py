import io
P = "ops/radius/AGENTS.md" if False else "AGENTS.md"
s = io.open(P, encoding="utf-8").read()
anchor = "**这一天的五条教训（比下面的纪律更贵，先读这个）：**"
assert s.count(anchor) == 1
ins = ("> **炮次台账口径（2026-11-17 12:40 起）**：`build/shotlog.tsv` 是唯一权威表，"
       "由 `python tools/shots.py table --tsv --md` 从判题 API 回填生成（提交号是唯一键，"
       "`tools/cannjudge.py submit` 成功后自动登记 sid）。审计发现此前 135 个变体里只有 1 个把 sid 写进了 NOTES.md，"
       "**能对账的只有 24 炮，另有 v154/v156–v162 等约 8 炮因没记 sid 而不可考**（判题 API 不提供列表接口）。"
       "以后每炮必须留下三样：sid、用例 1（Pass + µs）、用例 2（precision + µs），缺 sid 的炮不计入证据。\n\n")
s = s.replace(anchor, ins + anchor)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("AGENTS.md §0 已加入炮次台账口径")
