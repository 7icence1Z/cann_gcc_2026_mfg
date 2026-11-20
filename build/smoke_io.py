# -*- coding: utf-8 -*-
"""IO 模式冒烟：手算可验的小用例，验证 用例文件 -> kernel -> dump 的管路。

用例 A（手算）：
  x = [[0,0],[1,0],[5,5],[0.5,0],[2,0],[6,6]]   N=6
  y = [[0,0],[1,0],[6,6]]                       M=3
  r = 1.5 (r^2 = 2.25), K = 2, D = 2, IGN = 0
  ptr_x = [0,3,6] -> bx = 2 ; ptr_y = [0,3] -> by = 1
  ⇒ seg = (bx > 1) = true，b 恒 0 ⇒ 窗口 [0, 6) 全量；ign=0 ⇒ 不剔除
  查询 0 (0,0)：d2 = 0, 1, 50, 0.25, 4, 72      ⇒ 命中 j=0,1,3 ⇒ 前 2 个 = 0,1
  查询 1 (1,0)：d2 = 1, 0, 41, 0.25, 1, 61      ⇒ 命中 j=0,1,3,4 ⇒ 前 2 个 = 0,1
  查询 2 (6,6)：d2 = 72, 61, 2, 66.25, 52, 0    ⇒ 命中 j=2,5 ⇒ 前 2 个 = 2,5
  ⇒ row0 = [0,0,1,1,2,2]，row1 = [0,1,0,1,2,5]

用例 B（退化）：同形状，r = 0 ⇒ 该查询整段 (-1,-1)。
"""
import os
import struct
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOSTSIM = os.path.join(ROOT, "tools", "radius_hostsim.py")
KERNEL = os.path.join(ROOT, "ops", "radius", "v115-suffixlocal", "op_kernel", "radius.cpp")
WORK = os.path.join(ROOT, "build", "io_smoke")
os.makedirs(WORK, exist_ok=True)


def write_case(path, x, y, r, k, px, py, ign, dtype):
    x = np.ascontiguousarray(x)
    y = np.ascontiguousarray(y)
    if dtype == "f16":
        x = x.astype(np.float16).astype(np.float16)
        y = y.astype(np.float16).astype(np.float16)
        xb = np.ascontiguousarray(x).tobytes().hex()
        yb = np.ascontiguousarray(y).tobytes().hex()
    else:
        x = x.astype(np.float32)
        y = y.astype(np.float32)
        xb = np.ascontiguousarray(x).tobytes().hex()
        yb = np.ascontiguousarray(y).tobytes().hex()
    lines = [
        "%d %d %d %d %d %s" % (x.shape[0], y.shape[0], x.shape[1], k, 1 if ign else 0, dtype),
        float(r).hex(),
        "%d %d" % (len(px) - 1, len(py) - 1),
        " ".join(str(int(v)) for v in px),
        " ".join(str(int(v)) for v in py),
        xb,
        yb,
    ]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def run_io(case, out, bn=1):
    cmd = [sys.executable, HOSTSIM, "--kernel", KERNEL, "--io-case", case, "--io-out", out,
           "--io-bn", str(bn)]
    if os.name == "nt":
        pass
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        print("IO 失败 rc=%d" % p.returncode)
        print((p.stdout or "")[-3000:])
        print((p.stderr or "")[-3000:])
        return None
    if not os.path.exists(out):
        print("没有产出输出文件")
        print(p.stdout[-2000:])
        return None
    with open(out, "r", encoding="utf-8") as f:
        toks = f.read().split()
    e = int(toks[0])
    vals = [int(v) for v in toks[1:]]
    if len(vals) != 2 * e:
        print("输出长度不对: E=%d 但给了 %d 个值" % (e, len(vals)))
        return None
    arr = np.array(vals, dtype=np.int64).reshape(2, e)
    return arr


def main():
    rc = 0
    x = np.array([[0, 0], [1, 0], [5, 5], [0.5, 0], [2, 0], [6, 6]], dtype=np.float32)
    y = np.array([[0, 0], [1, 0], [6, 6]], dtype=np.float32)
    px = [0, 3, 6]
    py = [0, 3]

    # ---- A: 手算用例，bn=1 / bn=2 / bn=3 都必须给出同一结果 ----
    case = os.path.join(WORK, "A.txt")
    write_case(case, x, y, 1.5, 2, px, py, False, "f32")
    want0 = [0, 0, 1, 1, 2, 2]
    want1 = [0, 1, 0, 1, 2, 5]
    for bn in (1, 2, 3):
        out = os.path.join(WORK, "A_out_bn%d.txt" % bn)
        got = run_io(case, out, bn)
        if got is None:
            rc = 1
            continue
        ok = (list(got[0]) == want0) and (list(got[1]) == want1)
        print("A bn=%d  E=%d  row0=%s row1=%s  %s" % (bn, got.shape[1], list(got[0]), list(got[1]),
                                                      "OK" if ok else "MISMATCH"))
        if not ok:
            print("      期望 row0=%s row1=%s" % (want0, want1))
            rc = 1

    # ---- B: r = 0 退化 ----
    case = os.path.join(WORK, "B.txt")
    write_case(case, x, y, 0.0, 2, px, py, False, "f32")
    got = run_io(case, os.path.join(WORK, "B_out.txt"), 1)
    if got is None:
        rc = 1
    else:
        ok = bool((got == -1).all())
        print("B r=0   全 -1: %s" % ("OK" if ok else "FAIL %s %s" % (list(got[0]), list(got[1]))))
        if not ok:
            rc = 1

    # ---- C: D=3 + fp16 管路（只验形状与不越界，语义另说） ----
    x3 = np.array([[0, 0, 0], [1, 0, 0], [5, 5, 5], [0.5, 0, 0], [2, 0, 0], [6, 6, 6]],
                  dtype=np.float32)
    y3 = np.array([[0, 0, 0], [1, 0, 0], [6, 6, 6]], dtype=np.float32)
    case = os.path.join(WORK, "C.txt")
    write_case(case, x3, y3, 1.5, 2, px, py, False, "f16")
    got = run_io(case, os.path.join(WORK, "C_out.txt"), 1)
    if got is None:
        rc = 1
    else:
        ok = got.shape == (2, 6) and (got[0][...] >= -1).all()
        print("C f16 D=3 形状=%s row0=%s row1=%s  %s"
              % (got.shape, list(got[0]), list(got[1]), "OK(形状)" if ok else "FAIL"))
        if not ok:
            rc = 1

    print("\n冒烟结果: %s" % ("PASS" if rc == 0 else "FAIL"))
    return rc


if __name__ == "__main__":
    sys.exit(main())
