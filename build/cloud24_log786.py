# -*- coding: utf-8 -*-
"""把 v786-nruler4k 那发追加进台账（6 列，与表头同构）。"""
import pathlib

p = pathlib.Path("build/shotlog.tsv")
lines = p.read_text(encoding="utf-8", newline="").splitlines()
assert not any("6b055e4185ad43bbe05f0f86" in l for l in lines), "已登记过"

row = "\t".join([
    "2026-11-24 18:25:00",
    "v786-nruler4k",
    "6b055e4185ad43bbe05f0f86",
    "9.067 / 7.537 / 363.040 / 909.105 / 1319.246 / 459.619 / 9.420 / 7.890",
    "**8/8 Pass，precision 全 1，衍生 28.18（仪器，不承担分数）**；纯 host 一行 "
    "tiling->spin = (n-1)>>12，内核 md5 与 v784 逐字节相同 1E4C94B33E72944ED468D35C0991F6EA",
    "n 尺解码（基线 v784，1 档 72.9 µs）：c1 Δ0.02=0 档 / c2 Δ0.36=0 / c3 Δ287.5=**4 档** / c4 Δ277.2=**4 档** / "
    "c5 Δ1017=**14 档** / c6 Δ72.1=**1 档** / c7 0 / c8 0 ⇒ n：c3,c4∈[16385,20480]、c5∈[57345,61440]、c6∈[4097,8192]，"
    "v534 旧分箱成立；v642 那次空发根因是漏写 tiling->spin",
])

p.write_bytes((chr(10).join(lines + [row]) + chr(10)).encode("utf-8"))
print("rows:", len(lines) + 1)
