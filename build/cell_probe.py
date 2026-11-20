# -*- coding: utf-8 -*-
"""cell_probe —— 不编译、不跑 kernel，只对已有 dump 做「逐格 × 逐用例」对账。

用途：cell_diff 跑完一次会在 build/cell_diff/ 留下 case*.txt 与 out*.txt，
本脚本把它们与 radius_ref 的所有语义格逐元素比对，输出：
  1) 每格的总错数（升序）；
  2) 指定格的「每用例错数」；
  3) 指定格的**逐元素差异明细**（i, 槽位, got, want）——定位那 2 个坏元素靠这个。
"""
import argparse
import glob
import importlib.util
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, "tools", "ref_api.py")
WORK = os.path.join(ROOT, "build", "cell_diff")


def load_ref():
    spec = importlib.util.spec_from_file_location("ref_api", REF)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cell", default=None, help="输出该格的逐用例/逐元素明细")
    ap.add_argument("--top", type=int, default=8)
    ap.add_argument("--all", action="store_true", help="每个用例都列明细")
    a = ap.parse_args()

    ref = load_ref()
    cases = sorted(glob.glob(os.path.join(WORK, "case*.txt")))
    if not cases:
        print("没有 dump，先跑 tools/cell_diff.py")
        return 2

    rows = []
    for cp in cases:
        tag = os.path.basename(cp).replace(".txt", "")
        op = os.path.join(WORK, "out%s.txt" % tag.replace("case", ""))
        if not os.path.exists(op):
            print("缺 %s，跳过 %s" % (op, tag))
            continue
        c = ref.load_case(cp)
        got = ref.load_out(op)
        rows.append((tag, c, got))
    if not rows:
        print("没有可对账的 out")
        return 2

    tot = {}
    per = {}
    for cell in ref.MATRIX:
        nm = cell["name"]
        tot[nm] = 0
        per[nm] = {}
        for tag, c, got in rows:
            want = ref.golden(c, cell)
            v = -1 if got.shape != want.shape else int((got != want).sum())
            per[nm][tag] = v
            tot[nm] += max(0, v)

    print("用例数 %d，元素总数 %d" % (len(rows), sum(r[2].size for r in rows)))
    print("\n%-26s %8s   %s" % ("cell", "total", "逐用例"))
    for nm, v in sorted(tot.items(), key=lambda kv: (kv[1] < 0, kv[1]))[: a.top]:
        print("%-26s %8s   %s" % (nm, "SHAPE" if v < 0 else v,
                                  " ".join("%s:%s" % (t.replace("case", ""), per[nm][t])
                                           for t, _, _ in rows)))

    if a.cell:
        if a.cell not in tot:
            print("\n未知格: %s" % a.cell)
            return 2
        print("\n=== cell=%s（总错 %s）逐元素明细 ===" % (a.cell, tot[a.cell]))
        cell = ref.MATRIX_BY_NAME[a.cell]
        for tag, c, got in rows:
            want = ref.golden(c, cell)
            d = np.nonzero(got != want)
            if d[0].size == 0:
                continue
            print("\n[%s] %s  错 %d 个" % (tag, c, d[0].size))
            for r, p in zip(d[0].tolist(), d[1].tolist()):
                slot = p % c.k
                q = p // c.k
                print("   row%d  query=%d slot=%d/%d  got=%d  want=%d"
                      % (r, q, slot, c.k, got[r, p], want[r, p]))
                if not a.all and d[0].size > 3 and p == d[1][2]:
                    print("   ...（其余省略，用 --all 看全）")
                    break
    return 0


if __name__ == "__main__":
    sys.exit(main())
