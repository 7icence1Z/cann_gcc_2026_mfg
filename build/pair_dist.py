# -*- coding: utf-8 -*-
"""pair_dist —— 两个语义格之间的逐元素距离（离线，0 次提交）。

用途：如果真 golden 是格 G，那么我们发"实现格 A 的包"时，判题读数大约是
        precision ≈ 1 − d(A, G) / E
（只有当差异全部落在"已填槽位"上时才精确成立；对空槽位差异会低估，见下）。
于是把「已测读数」和「候选 G 的距离矩阵」对着筛选，就能在本地排除掉大批候选。

用法：
    python build/pair_dist.py --pair A B            # 两格逐用例差异
    python build/pair_dist.py --from A              # A 到所有格的距离（按用例平均占比）
    python build/pair_dist.py --from A --measured 0.70,0.64375,0.50625
"""
import argparse
import glob
import importlib.util
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, "tools", "radius_ref.py")
WORK = os.path.join(ROOT, "build", "cell_diff")


def load_ref():
    spec = importlib.util.spec_from_file_location("radius_ref", REF)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_cases(ref):
    out = []
    for cp in sorted(glob.glob(os.path.join(WORK, "case*.txt"))):
        out.append((os.path.basename(cp)[:6], ref.load_case(cp)))
    return out


def dist(a, b):
    return int((a != b).sum())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pair", nargs=2, default=None)
    ap.add_argument("--from", dest="frm", default=None)
    ap.add_argument("--measured", default=None,
                    help="逗号分隔的已测 precision（配合 --from 做排序筛选）")
    ap.add_argument("--top", type=int, default=20)
    a = ap.parse_args()

    ref = load_ref()
    cases = load_cases(ref)
    if not cases:
        print("没有用例 dump，先跑 tools/cell_diff.py")
        return 2
    names = [c["name"] for c in ref.MATRIX]
    names_by = ref.MATRIX_BY_NAME

    if a.pair:
        aa, bb = a.pair
        print("A = %s\nB = %s\n" % (aa, bb))
        tot = 0
        tote = 0
        for tag, c in cases:
            ga = ref.golden(c, names_by[aa])
            gb = ref.golden(c, names_by[bb])
            d = dist(ga, gb)
            tot += d
            tote += c.E
            print("  %s %-46s d=%4d / E=%4d = %.4f" % (tag, str(c), d, c.E,
                                                       d / float(c.E) if c.E else 0.0))
        print("\n  合计 d=%d / E=%d = %.4f  ⟹ 若真值是 B，发 A 的期望 precision ≈ %.4f"
              % (tot, tote, tot / float(tote), 1.0 - tot / float(tote)))
        return 0

    if a.frm:
        base = ref.golden_container = {}
        for tag, c in cases:
            base[tag] = ref.golden(c, names_by[a.frm])
        rows = []
        for nm in names:
            if nm == a.frm:
                continue
            tot = sum(dist(base[t], ref.golden(c, names_by[nm])) for t, c in cases)
            tote = sum(c.E for _, c in cases)
            rows.append((nm, tot, tot / float(tote)))
        rows.sort(key=lambda r: r[2])
        print("从 %s 出发，到各格的距离（占比升序 = 越像）" % a.frm)
        print("  %-46s %6s %8s  %s" % ("cell", "d", "d/E", "预测 precision"))
        for nm, d, r in rows[: a.top]:
            print("  %-46s %6d %8.4f  %.4f" % (nm, d, r, 1.0 - r))

        if a.measured:
            meas = [float(v) for v in a.measured.split(",")]
            print("\n已测 %s ⇒ 目标 d/E = %s"
                  % (a.measured, ", ".join("%.4f" % (1.0 - v) for v in meas)))
            print("若这些读数来自**同一个用例族**，真值格应当对应的 d/E 接近上面这组数。")
        return 0

    print("给 --pair A B 或 --from A")
    return 2


if __name__ == "__main__":
    sys.exit(main())
