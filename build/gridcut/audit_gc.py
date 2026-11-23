# -*- coding: utf-8 -*-
"""逐行核对 h1 / h2 / h1k 的 patch 落点（纯文本，不开设备）。

输出：对每份探针，把「插进去的那一行」按 **行号 + 花括号深度 + 所属循环** 定位，
并给出与基线相比每处的深度差（负 = 被你插的 `if` 包进去了）。
"""
import io
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASE = ROOT / "ops" / "radius" / "v592-bdknob" / "op_kernel" / "radius.cpp"
PR = ROOT / "build" / "_v549ab" / "probes"

MARKS = [
    ("chunk-loop", "for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {"),
    ("wave-loop", "for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {"),
    ("fill-q-loop", "// ---- 空槽收尾：(-1,-1)"),
    ("fill-put2", "RadiusPut2(sk, a, i * kk + c, -1, -1, a0, b0, a1, b1);"),
    ("flush-if", "// ---- [v464] chunk 攒批落 GM"),
    ("flush-dma", "DataCopyPad(gw0[sbase + f], v0, cp);"),
    ("next-chunk-end", "RadiusPut2(sk, a, (qbase + q) * kk + cntq"),
]


def depths(path):
    txt = io.open(path, encoding="utf-8").read()
    lines = txt.split("\n")
    d = 0
    out = {}
    for i, ln in enumerate(lines, 1):
        for tag, pat in MARKS:
            if pat in ln and tag not in out:
                out[tag] = (i, d, ln.strip()[:72])
        d += ln.count("{") - ln.count("}")
    return out, txt.count("{") - txt.count("}")


def main():
    b, bal_b = depths(BASE)
    print("base  花括号净值 = %d" % bal_b)
    for arm in ("h1", "h2", "h1k"):
        p = PR / (arm + ".cpp")
        if not p.is_file():
            print("%-5s 缺文件" % arm)
            continue
        a, bal = depths(p)
        print("\n== %s ==  花括号净值 = %d" % (arm, bal))
        for tag, _ in MARKS:
            ib, db, _tb = b[tag]
            ia, da, ta = a[tag]
            flag = "" if db == da else "   <<< 深度变了 %+d" % (da - db)
            print("  %-14s L%-5d 深=%d (base L%d 深=%d)%s" % (tag, ia, da, ib, db, flag))
        txt = io.open(p, encoding="utf-8").read().split("\n")
        for i, ln in enumerate(txt, 1):
            if "只删不增" in ln or "[h1k]" in ln:
                print("  patch L%-5d %s" % (i, ln.strip()[:96]))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
