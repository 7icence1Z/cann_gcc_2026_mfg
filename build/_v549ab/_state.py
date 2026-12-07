# -*- coding: utf-8 -*-
"""检查远端夹具/任务状态（避免 PowerShell 引号雷）。"""
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ab2", HERE / "ab2.py")
ab2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab2)
R = ab2.REM
FX = ["c3o950", "c3o950b", "c3o1000", "c3o1210", "c3o950r0", "c3o950thin"]

cmd = "cd %s; " % R
for f in FX:
    cmd += "echo -n '%s: '; ls fx_%s 2>/dev/null | tr '\\n' ' '; echo; " % (f, f)
cmd += "echo; echo -n 'job_done='; grep -c '^[0-9]* rc=' rep_c3o950_v574.out 2>/dev/null; "
cmd += "pgrep -f rep.sh >/dev/null && echo RUNNING || echo IDLE; "
cmd += "md5sum rep_c3o950_v574/*.bin 2>/dev/null | cut -c1-32 | sort | uniq -c | sort -rn | head -3; "
cmd += "[ -f rep_c3o950_v574.out ] && grep -A6 'md5 ' rep_c3o950_v574.out | tail -8"
ab2.sh(cmd, 300)
