# -*- coding: utf-8 -*-
"""明早备料体检：字节、LF、控制字符、包内 md5 与上传集。"""

import hashlib
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
FILES = [
    "build/asks/PASTE_ONE.md",
    "build/asks/ASK_1_ptr_endpoints.md",
    "build/asks/ASK_2_semantic_replay.md",
    "build/cov278/REPORT.md",
    "build/cov278/gate_out.txt",
    "build/cov278/mk_v278.py",
    "build/cov278/val_278.py",
    "build/cov278/_gate.py",
    "build/cov278/_paste.py",
    "ops/radius/v278-portfolio/NOTES.md",
    "ops/radius/v278-portfolio/op_kernel/radius.cpp",
]
print("%-46s %8s %4s %4s %4s" % ("file", "bytes", "CR", "CTL", "LF"))
bad = 0
for rel in FILES:
    p = ROOT / rel
    raw = p.read_bytes()
    cr = raw.count(b"\r")
    txt = raw.decode("utf-8")
    ctl = [c for c in txt if ord(c) < 0x20 and c not in "\n\t"]
    print("%-46s %8d %4d %4d %4d" % (rel, len(raw), cr, len(ctl), txt.count("\n")))
    if cr or ctl:
        bad += 1

print()
print("上传集（S2 认定的 8 个文件）：")
PKG = ROOT / "ops/radius/v278-portfolio"
UP = ["CMakeLists.txt", "README.md", "op_host/CMakeLists.txt", "op_host/radius.cpp",
      "op_kernel/CMakeLists.txt", "op_kernel/radius.cpp",
      "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"]
tot = 0
for rel in UP:
    raw = (PKG / rel).read_bytes()
    tot += len(raw)
    print("  %-30s %6d  %s" % (rel, len(raw), hashlib.md5(raw).hexdigest()[:12]))
print("  合计 %d B（编译悬崖 390 KB）" % tot)

B5 = ROOT / "ops/radius/v277-row0minus/op_kernel/radius.cpp"
B1 = ROOT / "ops/radius/v218-wrapscan/op_kernel/radius.cpp"
print()
print("vs v277 kernel md5:", hashlib.md5(B5.read_bytes()).hexdigest())
print("vs v278 kernel md5:", hashlib.md5((PKG / 'op_kernel/radius.cpp').read_bytes()).hexdigest())
print("vs v218 kernel md5:", hashlib.md5(B1.read_bytes()).hexdigest())
print("HYGIENE:", "PASS" if bad == 0 else "FAIL")
raise SystemExit(0 if bad == 0 else 1)
