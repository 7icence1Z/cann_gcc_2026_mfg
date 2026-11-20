# -*- coding: utf-8 -*-
"""把判题结果的**完整 JSON** 打出来，看有没有 per-case 的细节字段
（我之前的 fmt_result 只取了 label/time/tbest/status/precision_ratio 五个）。
若有 mismatch 明细 / case 名字 / 期望值片段，那 13 个元素就能直接定位。
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import cannjudge as cj

sid = sys.argv[1] if len(sys.argv) > 1 else "6afad0ba6bd0f9be371c793e"
r = cj.request("GET", f"/api/submissions/{sid}")
print("=== top-level keys ===")
print(sorted(r.keys()))
print("=== full json (truncated per-string) ===")
txt = json.dumps(r, ensure_ascii=False, indent=2)
if len(txt) > 12000:
    txt = txt[:12000] + "\n... (truncated)"
print(txt)
