# -*- coding: utf-8 -*-
"""读判题机编译日志。用法：python -B build\\_read_compile_msg.py <sid>

为什么需要这个：`tools/cannjudge.py query` 只打印 id/status/score/verdict + 逐格表，
**把 `result[i].msg` 整个丢掉了** —— 而判题机的编译器输出全在那个字段里。
（`tools/` 是冻结区，不许改 cannjudge.py ⇒ 单独做这个读取器。）
"""
import importlib.util
import sys
from pathlib import Path

if len(sys.argv) < 2:
    sys.exit("用法: python -B build\\_read_compile_msg.py <sid> [--grep <substr>]")

SID = sys.argv[1]
PAT = sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == "--grep" else None

spec = importlib.util.spec_from_file_location("cj", Path("tools/cannjudge.py"))
cj = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cj)

r = cj.request("GET", "/api/submissions/%s" % SID)
print("sid      : %s" % r.get("_id"))
print("status   : %s" % r.get("status"))
print("create   : %s" % r.get("create_time"))
print("score    : %s" % r.get("score"))
print()

for i, c in enumerate(r.get("result") or []):
    st = c.get("testcase_status")
    msg = c.get("msg") or ""
    t = c.get("time")
    pr = c.get("precision_ratio")
    print("=" * 96)
    print("[case %d] status=%s time=%s prec=%s   msg_len=%d" % (i + 1, st, t, pr, len(msg)))
    print("=" * 96)
    if not msg:
        print("  (空)")
        continue
    lines = msg.split("\n")
    if PAT:
        lines = [L for L in lines if PAT in L] or ["  (无匹配 %r)" % PAT]
    for L in lines:
        print(L)
    print()
