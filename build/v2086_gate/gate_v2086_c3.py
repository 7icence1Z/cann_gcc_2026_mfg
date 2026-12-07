#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2086-c3-roww 精简门禁（<=20 例，2 分钟内）：40 线程真同步，A=标量链金标，B=CSR 臂首试。

原理：驱动 `_A.exe` 编译成 `RADIUS_HAVE_VEC` 关闭（走逐点标量链 = 朴素全扫等价物），
      `_B.exe` 打开向量面（`Process()` 里 c3 的真实路由 `RadiusGlobalCSR<2,true>` 优先），
      两者对同一 fixture 各写一份 out0/out1，**逐字节相等**才算语义等价。
      每例还打印 `ok=`（CSR 接管的核数）/`nqsum`/`unwritten0`/`unwritten1`。

用法： python -X utf8 -B build/v2086_gate/gate_v2086_c3.py
"""
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "v2086_gate" / "_out"
A = OUT / "_A.exe"
B = OUT / "_B.exe"

# name, n, m, d, k, r, fp16, ign, same, hot, expect_csr
CASES = [
    ("c3-judge-body",     16384, 1500, 2, 64, 0.054, 1, 0, 0, 0, 1),   # 判题 c3 本体（h=37）
    ("c3-judge-f32",      16384, 1500, 2, 64, 0.054, 0, 0, 0, 0, 1),   # 同形状 fp32
    ("c3-judge-same",     16384, 1500, 2, 64, 0.054, 1, 0, 1, 0, 1),   # 同点集
    ("c3-judge-ign",      16384, 1500, 2, 64, 0.054, 1, 1, 1, 0, 1),   # ignSame 罚项
    ("c3-k96",            16384, 1500, 2, 96, 0.054, 1, 0, 0, 0, 1),   # 行更空
    ("c3-k128",           16384, 1500, 2,128, 0.054, 1, 0, 0, 0, 1),   # 行 29% 实
    ("c3-n4096",           4096, 1024, 2, 64, 0.107, 1, 0, 0, 0, 1),   # n 下界
    ("c3-n8192",           8192, 1024, 2, 64, 0.076, 1, 0, 0, 0, 1),   # 中等
    ("c3-n16385",         16385, 1500, 2, 64, 0.054, 1, 0, 0, 0, 1),   # 奇数尾（m 取 1500 才够 scratch）
    ("c3-d3-n4096",        4096, 1024, 3, 64, 0.110, 1, 0, 0, 0, 1),   # D=3 邻档
    ("c3-d3-ign",          4096, 1024, 3, 64, 0.110, 1, 1, 1, 0, 1),   # D=3 + ignSame
    ("c3-sparse",          4096, 1024, 2, 64, 0.001, 1, 0, 0, 0, 1),   # 极稀疏（整行空）
    ("c3-k32-nofit",       4096, 1024, 2, 32, 0.107, 1, 0, 0, 0, 0),   # m*k*8<oTot ⇒ 预期 fail-open
    ("c3-r0",              4096, 1024, 2, 64, 0.0,   1, 0, 0, 0, 0),   # r=0 退化 ⇒ 预期 fail-open
    ("c3-m1000-nofit",     4096, 1000, 2, 64, 0.107, 1, 0, 0, 0, 0),   # m<1024 ⇒ 预期 fail-open
    ("c4-hot",            20480, 4096, 2, 64, 0.130, 0, 0, 0, 2, 1),   # 偏斜对照（非 c3 但不回退）
]


def run(exe, outb, c):
    _, n, m, d, k, r, f16, ign, same, hot, _e = c
    p = subprocess.run([str(exe), str(outb), str(n), str(m), str(d), str(k), repr(r),
                        str(f16), str(ign), str(same), str(hot)],
                       cwd=str(OUT), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.stdout + p.stderr


def parse(txt, tag):
    vals = {}
    for line in txt.splitlines():
        if line.startswith(tag):
            for kv in line.split():
                if "=" in kv:
                    a, b = kv.split("=", 1)
                    try:
                        vals[a] = int(b)
                    except ValueError:
                        vals[a] = b
            break
    return vals


def main():
    if not (A.exists() and B.exists()):
        print("FAIL: 缺编译产物 %s / %s" % (A, B))
        return 1
    bad = 0
    print("=" * 108)
    print("v2086-c3-roww 精简门禁：%d 例 × 40 线程真同步（A=标量链 / B=CSR 臂）" % len(CASES))
    print("=" * 108)
    for c in CASES:
        nm = c[0]
        fa = OUT / ("_f_%s_A.bin" % nm)
        fb = OUT / ("_f_%s_B.bin" % nm)
        ta = run(A, fa, c)
        tb = run(B, fb, c)
        va = parse(ta, "SCALAR")
        vb = parse(tb, "CSR")
        same = (fa.read_bytes() == fb.read_bytes()) if fa.exists() and fb.exists() else False
        ok = vb.get("ok", -1)
        nqs = vb.get("nqsum", -1)
        unw = vb.get("unwritten0", -1) + vb.get("unwritten1", -1)
        exp = "CSR" if c[10] else "回退"
        good = same and (ok == (40 if c[10] else 0)) and unw == 0
        if c[10]:
            good = good and nqs == c[2]
        if not good:
            bad += 1
        print("  %-16s n=%-5d m=%-4d d=%d k=%-3d r=%-6s f16=%d  A==B:%-5s ok=%2d/40 "
              "nqsum=%d/%d unw=%d  预算[%s] %s"
              % (nm, c[1], c[2], c[3], c[4], c[5], c[6], same, ok, nqs, c[2], unw,
                 exp, "PASS" if good else "FAIL"))
    print("-" * 108)
    print("RESULT: %s   (%d/%d 过，%d 例不过)" % ("PASS" if bad == 0 else "FAIL",
                                               len(CASES) - bad, len(CASES), bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
