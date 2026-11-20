# -*- coding: utf-8 -*-
"""把 tools/radius_hostsim.py 复制成 build/_v223_hostsim.py，只把 BUILD 改成可用环境变量指定。

用途：A/B 亲测要用**私有**编译目录，避免与其它 agent 共享 build/radius_io.exe 串味。
其余提取逻辑（CORE 段 / DRIVER / IO_MAIN）逐字节沿用权威工具，不重写。
"""
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "tools", "radius_hostsim.py")
DST = os.path.join(ROOT, "build", "_v223_hostsim.py")

OLD = "BUILD = os.path.join(ROOT, 'build')"
NEW = ("BUILD = os.environ.get('RADIUS_PRIVATE_BUILD') or "
       "os.path.join(ROOT, 'build')")

with io.open(SRC, "r", encoding="utf-8", newline="") as f:
    text = f.read()
if text.count(OLD) != 1:
    raise SystemExit("BUILD 行匹配 %d 次" % text.count(OLD))
text = text.replace(OLD, NEW, 1)
with io.open(DST, "w", encoding="utf-8", newline="\n") as f:
    f.write(text)
print("写出", DST, os.path.getsize(DST), "B；BUILD 行已改为环境变量 RADIUS_PRIVATE_BUILD")
