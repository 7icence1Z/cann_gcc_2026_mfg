# -*- coding: utf-8 -*-
"""跑一次 _suite_vec 并把编译错误按"缺哪个 API"分类（用于证明盲点与父包同源）。"""
import collections
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
pkg = sys.argv[1] if len(sys.argv) > 1 else "v2074-c5-slab-c4-wb"
r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(ROOT / "build/_suite_vec.py"), pkg],
                   cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
out = (r.stdout or "") + (r.stderr or "")
pat_dec = re.compile(r"'(\w+)' was not declared in this scope")
pat_nom = re.compile(r"no matching function for call to '(\w+)")
cnt = collections.Counter()
for line in out.split("\n"):
    if "error:" not in line:
        continue
    m = pat_dec.search(line)
    if m:
        cnt["缺声明:" + m.group(1)] += 1
        continue
    m = pat_nom.search(line)
    if m:
        cnt["缺重载:" + m.group(1)] += 1
        continue
    cnt["其它"] += 1
print("pkg =", pkg, " rc =", r.returncode)
for k, v in cnt.most_common():
    print("  %-28s %4d" % (k, v))
for line in out.split("\n"):
    if "套件" in line or "编译 OK" in line or "编译失败" in line:
        print("  |", line.strip())
