#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 `tools/shots.py table --tsv` 里还没进 build/shotlog.tsv 的行补进去。

背景：`shots.py sync` 只写 build/shots_cache.json，不写台账；台账要靠 `table --tsv` 的行。
本项目已经踩过两次"cache 有了、tsv 没行 ⇒ shots_verify 数字对不上"。
本脚本按 sid 去重，只追加缺的行，UTF-8 + LF，不动已有行。
"""
from __future__ import annotations

import io
import os
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TSV = os.path.join(REPO, "build", "shotlog.tsv")


def main() -> int:
    p = subprocess.run([sys.executable, "-X", "utf8", "-B", os.path.join("tools", "shots.py"), "table", "--tsv"],
                       cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        print("!! shots.py table 失败\n" + (p.stderr or "")[-800:])
        return 2
    have = io.open(TSV, encoding="utf-8", newline="").read().split("\n")
    known = set()
    for line in have:
        f = line.split("\t")
        if len(f) >= 3:
            known.add(f[2].strip())
    added = []
    for line in p.stdout.split("\n"):
        if not line.strip() or line.startswith("样例行"):
            continue
        f = line.rstrip().split("\t")
        if len(f) < 3:
            continue
        sid = f[2].strip()
        if sid and sid not in known:
            known.add(sid)
            added.append(line.rstrip())
    if not added:
        print("台账无缺失（%d 行）" % (len(have) - 1))
        return 0
    body = io.open(TSV, encoding="utf-8", newline="").read().rstrip("\n")
    io.open(TSV, "w", encoding="utf-8", newline="").write(body + "\n" + "\n".join(added) + "\n")
    print("补 %d 行：" % len(added))
    for a in added:
        print("  " + a[:110])
    return 0


if __name__ == "__main__":
    sys.exit(main())
