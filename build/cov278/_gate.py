# -*- coding: utf-8 -*-
"""跑门禁并把输出按 UTF-8 存盘（PowerShell 的 '>' 在本机会写 UTF-16）。"""

import io
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
OUT = ROOT / "build/cov278/gate_out.txt"

cmd = [sys.executable, "-B", "tools/pre_submit.py",
       "ops/radius/v278-portfolio", "--semantics", "probe"]
p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                   encoding="utf-8", errors="replace")
txt = (p.stdout or "") + (p.stderr or "")
with io.open(str(OUT), "w", encoding="utf-8", newline="\n") as f:
    f.write(txt)
print(txt[-4000:])
print("--- exit=%d  saved=%s (%d B)" % (p.returncode, OUT.name, len(txt.encode("utf-8"))))
raise SystemExit(p.returncode)
