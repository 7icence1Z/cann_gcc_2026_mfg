# -*- coding: utf-8 -*-
"""把 wr511_lad_{0,512,1024,2048,4096}.txt 拼成阶梯表：每格一行，列 = 五档读数与四段增量。

阶梯定义（见 build/devlab/wr/wr511_ladder.py）：
    R1(512) 入口 | R2(1024) +造表+准备 | R3(2048) +装载 | R4(4096) +扫描 | d0 +空槽+写出
"""
import io
import re
import sys

HERE = "build/devlab/wr/"
STEPS = [("d0", "wr511_lad_0.txt"), ("R1", "wr511_lad_512.txt"),
         ("R2", "wr511_lad_1024.txt"), ("R3", "wr511_lad_2048.txt"),
         ("R4", "wr511_lad_4096.txt")]
PAT = re.compile(r"^CELL fp16=(\d) n=(\d+)\s+m=(\d+)\s+K=(\d+)\s+fills=(\d+)\s+\|\s*d0:\s*([0-9.]+)")


def load(fn):
    out = {}
    for ln in io.open(HERE + fn, encoding="utf-8", errors="replace"):
        m = PAT.match(ln.strip())
        if not m:
            continue
        key = (int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)))
        v = float(m.group(6))
        out[key] = min(v, out.get(key, v))
    return out


def main():
    cols = []
    for nm, fn in STEPS:
        try:
            cols.append((nm, load(fn)))
        except FileNotFoundError:
            print("缺文件", fn)
            return
    keys = sorted(set(cols[0][1]))
    print("%-30s %8s %8s %8s %8s %8s | %8s %8s %8s %8s" % (
        "cell", "d0", "R1", "R2", "R3", "R4", "入口", "+表+备", "+装载", "+扫描"))
    print("-" * 118)
    tot = [0.0] * 4
    nrow = 0
    small = []
    for k in keys:
        row = []
        ok = True
        for _, d in cols:
            if k not in d:
                ok = False
                break
            row.append(d[k])
        if not ok:
            continue
        d0, r1, r2, r3, r4 = row
        inc = (r1, r2 - r1, r3 - r2, r4 - r3)
        tag = "%-30s" % ("%d/%d/%d/%d/%d" % k)
        print("%s %8.2f %8.2f %8.2f %8.2f %8.2f | %8.2f %8.2f %8.2f %8.2f" % (
            tag, d0, r1, r2, r3, r4, inc[0], inc[1], inc[2], inc[3]))
        for i in range(4):
            tot[i] += inc[i]
        nrow += 1
        if k[0] == 0 and k[1] <= 2048:
            small.append((k, d0, r1, r2, r3, r4))
    print("-" * 118)
    print("合计（%d 格） 入口 %.2f  造表+准备 %.2f  装载 %.2f  扫描 %.2f" % (
        nrow, tot[0], tot[1], tot[2], tot[3]))
    print()
    print("== 小 n fp32 臂（12 格，与判题 µs 格同族）==")
    print("%-24s %7s %7s %7s %7s %7s  %7s %7s" % ("cell", "d0", "R1", "R2", "R3", "R4", "空槽+写", "写出占比"))
    for k, d0, r1, r2, r3, r4 in small:
        print("%-24s %7.2f %7.2f %7.2f %7.2f %7.2f  %7.2f %7.0f%%" % (
            "%d/%d/%d/%d" % k[:4], d0, r1, r2, r3, r4, d0 - r4,
            100.0 * (d0 - r4) / d0 if d0 > 0 else 0.0))


if __name__ == "__main__":
    sys.exit(main())
