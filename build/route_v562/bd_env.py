# -*- coding: utf-8 -*-
"""远端环境探针（python?、numpy?、核数）—— 用来决定夹具是在远端生成还是分块上传。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build"))
import _devlab  # noqa: E402

SH = """which python3 python 2>/dev/null
python3 -c 'import numpy,sys;sys.stdout.write("numpy="+numpy.__version__+chr(10))' 2>&1 | head -2
grep -c "" /dev/null 2>/dev/null
nproc
"""
r = _devlab.sh(SH)
print("rc=%s" % r.get("rc"))
print(r.get("out"))
print("err:", (r.get("err") or "")[:300])
