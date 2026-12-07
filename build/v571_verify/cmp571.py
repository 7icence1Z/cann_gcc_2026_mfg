#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""cmp571.py -- v571-scratch-sort vs v550-seghalf 双机 OUTBIN 逐字节对拍 + 独立 numpy 复算

用法：
  python -X utf8 -B build\\v571_verify\\cmp571.py table            # 六夹具总表
  python -X utf8 -B build\\v571_verify\\cmp571.py diff F2          # 逐元素差分详情
只读本地 build/v571_verify/out/*.bin 与 fx/*；不联网、不写目标包。
"""
import sys, pathlib, hashlib
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
FX = ["F1", "F2", "F3", "F4", "F5", "F6"]


def meta(fx):
    d = {}
    t = (HERE / "fx" / fx / "meta.txt").read_text().split()
    for i, key in enumerate(["m", "K", "n", "D", "bx", "by", "r", "dtype"]):
        d[key] = t[i]
    d["m"] = int(d["m"]); d["K"] = int(d["K"]); d["n"] = int(d["n"]); d["D"] = int(d["D"])
    d["bx"] = int(d["bx"]); d["by"] = int(d["by"]); d["r"] = float(d["r"])
    return d


def load(fx, who, tag="s1"):
    p = HERE / "out" / ("%s_%s_%s.bin" % (who, fx, tag))
    if not p.exists():
        return None
    raw = p.read_bytes()
    return np.frombuffer(raw, dtype=np.int64).copy()


def golden(fx, order="wrap"):
    """独立 numpy 复算（float32 逐分量顺序求和，与题面同算式）。

    order="wrap" ：落位序 = 窗口 [xb,xbe) ↑ ++ [xbe,n) ↑ ++ [0,xb) ↑（v571 NOTES §2）
    order="head" ：落位序 = 全局命中 F 的前 c 个 ++ 回绕段（本仓定案 / v550 口径）
    """
    mm = meta(fx)
    m, K, n, D, bx, by, r = mm["m"], mm["K"], mm["n"], mm["D"], mm["bx"], mm["by"], mm["r"]
    dt = np.float16 if mm["dtype"] == "fp16" else np.float32
    x = np.fromfile(HERE / "fx" / fx / "x.bin", dtype=dt).reshape(n, D).astype(np.float32)
    y = np.fromfile(HERE / "fx" / fx / "y.bin", dtype=dt).reshape(m, D).astype(np.float32)
    px = np.fromfile(HERE / "fx" / fx / "ptrx.bin", dtype=np.int64)
    py = np.fromfile(HERE / "fx" / fx / "ptry.bin", dtype=np.int64)
    r2 = np.float32(r * r) if r > 0 else np.float32(0.0)
    out = np.full((2, m * K), -1, dtype=np.int64)
    full = np.zeros(n, dtype=bool)          # 全局命中（升序 lane）
    for i in range(m):
        # 逐分量顺序 fp32 求和：((dx*dx)+(dy*dy))+(dz*dz)
        dx = np.float32(x[:, 0] - y[i, 0])
        d2 = np.float32(dx * dx)
        dy = np.float32(x[:, 1] - y[i, 1])
        d2 = np.float32(d2 + np.float32(dy * dy))
        if D == 3:
            dz = np.float32(x[:, 2] - y[i, 2])
            d2 = np.float32(d2 + np.float32(dz * dz))
        hit = d2 <= r2
        b = 0
        while b + 1 < by and py[b + 1] <= i:
            b += 1
        bc = min(b, bx - 1)
        xb, xbe = int(px[bc]), int(px[bc + 1])
        xbe = min(xbe, n); xb = min(xb, xbe)
        win = hit[xb:xbe]
        c = int(win.sum())
        if order == "wrap":
            order_j = list(range(xb, xbe)) + list(range(xbe, n)) + list(range(0, xb))
            lst = [j for j in order_j if hit[j]][:K]
        else:
            F = [j for j in range(n) if hit[j]]
            L = [j for j in list(range(xb, n)) + list(range(0, xb)) if hit[j]]
            lst = (F[:min(c, K)] + L[c:])[:K]
        for t, j in enumerate(lst):
            out[0, i * K + t] = i
            out[1, i * K + t] = j
    return out.reshape(-1)


def cmp_two(a, b):
    """a = arm 输出（展平），b = 基准（展平）。返回 (mismatch 元素数, 首个差异详情)"""
    n = min(len(a), len(b))
    ne = int((a[:n] != b[:n]).sum())
    idx = np.nonzero(a[:n] != b[:n])[0]
    first = None
    if len(idx):
        e = int(idx[0])
        first = (e, int(a[e]), int(b[e]))
    return ne, first, len(idx)


def decode(fx, e):
    mm = meta(fx)
    E = mm["m"] * mm["K"]
    row, slot = (0, e) if e < E else (1, e - E)
    return row, slot // mm["K"], slot % mm["K"]


def table():
    print("%-4s %-5s %-6s %-7s %-10s %-10s %-10s %-12s %s" %
          ("fx", "dtype", "shape", "arm", "rc", "kernel_md5", "OUTBIN_md5", "mismatch", "首个差异槽"))
    for fx in FX:
        mm = meta(fx)
        shape = "m%d K%d n%d D%d b%d/%d" % (mm["m"], mm["K"], mm["n"], mm["D"], mm["bx"], mm["by"])
        ref = load(fx, "p550")
        for who, kmd5 in (("p550", "1f13c83ed2bda18bb725166ad6e406e2"),
                          ("p571", KMD5)):
            arr = load(fx, who)
            if arr is None:
                print("%-4s %-5s %-18s %-6s %-7s %-10s %-10s %-12s %s" %
                      (fx, mm["dtype"], shape, who, "?", kmd5, "-", "RE/无输出", "-"))
                continue
            md5 = hashlib.md5(arr.tobytes()).hexdigest()[:16]
            ne, first, nidx = cmp_two(arr, ref)
            if first is None:
                desc = "-"
            else:
                e, va, vb = first
                row, q, s = decode(fx, e)
                desc = "e%d row%d q%d slot%d: %d vs %d" % (e, row, q, s, va, vb)
            print("%-4s %-5s %-18s %-6s %-7s %-10s %-10s %-12s %s" %
                  (fx, mm["dtype"], shape, who, "0", kmd5[:10], md5, "%d/%d" % (ne, len(ref)), desc))


def diff(fx):
    mm = meta(fx)
    for who in ("p550", "p571"):
        arr = load(fx, who)
        for order in ("wrap", "head"):
            g = golden(fx, order)
            ne, first, nidx = cmp_two(arr, g)
            print("%s vs numpy(%-4s): mismatch=%d/%d %s" % (who, order, ne, len(g),
                  "" if first is None else "first e%d row%d q%d slot%d: %d vs %d" %
                  ((first[0],) + decode(fx, first[0]) + (first[1], first[2]))))
    print()
    a, b = load(fx, "p571"), load(fx, "p550")
    idx = np.nonzero(a != b)[0]
    print("%s: p571 vs p550 差异元素 %d 个" % (fx, len(idx)))
    for e in idx[:24]:
        row, q, s = decode(fx, e)
        print("  e%-6d row%d query=%-3d slot=%-2d   p571=%-5d  p550=%-5d" % (e, row, q, s, a[e], b[e]))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    KMD5 = (HERE / "kernel_md5_p571.txt")
    KMD5 = KMD5.read_text().strip() if KMD5.exists() else "0f8a5a93efa3ab0b0ed7e303203bd8f0"
    cmd = sys.argv[1] if len(sys.argv) > 1 else "table"
    if cmd == "table":
        table()
    elif cmd == "diff":
        diff(sys.argv[2])
    else:
        print(__doc__)
