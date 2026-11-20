# -*- coding: utf-8 -*-
"""探针作用域统计：哪些用例的查询真的会拿到 b != 0（⇒ 探针会把该槽写成 (-2,-2)）。

批号口径与 kernel 一致（op_kernel/radius.cpp:189-208）：
    b=0；若 py[mid] <= q0 二分起头；之后 while (b+1 < by && py[b+1] <= i) ++b
⇒ 批 0 为空（py[1] == py[0]）时，查询 0 的批号就已经是 1。
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CASES = os.path.join(ROOT, "build", "check_v211", "cases")


def read_index():
    rows = []
    with open(os.path.join(CASES, "index.tsv"), encoding="utf-8") as f:
        for ln in f:
            t = ln.rstrip("\n").split("\t")
            if len(t) < 11:
                continue
            rows.append(dict(idx=int(t[0]), tag=t[1], m=int(t[3]), k=int(t[5]),
                             bx=int(t[9]), by=int(t[10])))
    return rows


def main():
    rows = read_index()
    print("用例文件数 = %d" % len(rows))
    by1_nonzero = 0
    bygt1_lead_empty = 0
    bygt1 = []
    for c in rows:
        with open(os.path.join(CASES, "case%03d.txt" % c["idx"]), encoding="utf-8") as f:
            t = f.read().split()
        bx, by = int(t[7]), int(t[8])
        off = 9 + bx + 1
        py = [int(v) for v in t[off:off + by + 1]]
        b = [0] * c["m"]
        cur = 0
        for i in range(c["m"]):
            while (cur + 1) < by and py[cur + 1] <= i:
                cur += 1
            b[i] = cur
        nb0 = sum(1 for v in b if v == 0)
        nbnz = c["m"] - nb0
        if by == 1:
            if nbnz:
                by1_nonzero += 1
        else:
            bygt1.append((c["idx"], by, c["m"], nbnz, py, b[0]))
            if b[0] != 0:
                bygt1_lead_empty += 1
    print("by == 1 的用例里出现 b!=0 的条数 = %d（必须 0 ⇒ 探针在 by==1 上结构性惰性）"
          % by1_nonzero)
    print("by > 1 的用例数 = %d；其中'查询 0 的批号已 != 0'（= 前导批为空）的条数 = %d"
          % (len(bygt1), bygt1_lead_empty))
    print("\ncase  by  M   b!=0查询数 py                      查询0的b")
    for idx, by, m, nbnz, py, b0 in bygt1:
        print("%04d  %2d %3d %10d  %-22s %5d"
              % (idx, by, m, nbnz, str(py)[:22], b0))


if __name__ == "__main__":
    main()
