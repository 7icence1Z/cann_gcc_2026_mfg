# -*- coding: utf-8 -*-
"""幂等重放门：证明 `build/v2140_patch.py` 能从父包**干净重建**出当前内核（逐字节）。

做法：备份当前内核 -> 用父包内核覆盖 -> 跑 patch -> 与备份比 md5；不一致就回滚。
"""
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

PKG = Path("ops/radius/v2140-csr-stage4/op_kernel/radius.cpp")
PAR = Path("ops/radius/v2125-us4-c8unlock-div32/op_kernel/radius.cpp")
BAK = Path("build/v2140_verify_out/cur_radius.cpp")

BAK.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(PKG, BAK)
h_before = hashlib.md5(BAK.read_bytes()).hexdigest()
print("current kernel md5 = %s  (%d B)" % (h_before, BAK.stat().st_size))

shutil.copyfile(PAR, PKG)
print("父包内核已就位（%d B），开始重放 patch..." % PAR.stat().st_size)
r = subprocess.run([sys.executable, "-X", "utf8", "-B", "build/v2140_patch.py"],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
print(r.stdout.strip())
if r.returncode != 0:
    print(r.stderr.strip()[-500:])
    shutil.copyfile(BAK, PKG)
    print("!! patch 重放失败，已回滚")
    sys.exit(1)

h_after = hashlib.md5(PKG.read_bytes()).hexdigest()
raw = PKG.read_bytes()
print("replay md5 = %s  (%d B)  CRLF=%d  裸CR=%d"
      % (h_after, len(raw), raw.count(b"\r\n"), raw.count(b"\r") - raw.count(b"\r\n")))
if h_after != h_before:
    shutil.copyfile(BAK, PKG)
    print("!! 重放结果与当前内核不一致，已回滚（说明手改动没进 patch 脚本）")
    sys.exit(1)
print("RESULT: IDEMPOTENT OK —— patch 脚本能从干净父包逐字节重建本包")
