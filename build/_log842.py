# -*- coding: utf-8 -*-
"""登记 v842-chunkfill 的判题读数。"""
import pathlib

FIELDS = [
    "2026-11-25 01:59",
    "v842-chunkfill",
    "6b05d08d85ad43bbe08d8070",
    "8.857 / 7.287 / 69.189 / 644.632 / 396.992 / 415.006 / 9.407 / 7.547",
    "**8/8 Pass prec 1，衍生 32.1**；c5 **+28%（归一后 +31%）⇒ 首-K 提前收工关门**。"
    "c5 的 `used` 确实 >512（分块路真进去了），但行填不满 `k=64` ⇒ **c5 每格候选命中密度 < 12.5%**；"
    "分块只是把同样多的 lane 切成 3~6 次调用，每次多付 2 道 `PIPE_ALL` + 一次 `GatherMask` setup ⇒ +87 µs。"
    "c4 644.6 只是窗口（`used≈250<512`，一行未变）。同发窗口全线变快（c1 −4.5% / c2 −4.2% / c3 −4.1% / c6 −2.1%），"
    "所以这个负结果不是窗口造成的。",
    "",
]

p = pathlib.Path("build/shotlog.tsv")
t = p.read_text(encoding="utf-8")
assert "v842-chunkfill" not in t, "already registered"
if not t.endswith("\n"):
    t += "\n"
p.write_text(t + "\t".join(FIELDS) + "\n", encoding="utf-8", newline="\n")
print("rows", len(p.read_text(encoding="utf-8").splitlines()))
