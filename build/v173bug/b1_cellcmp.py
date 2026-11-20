# -*- coding: utf-8 -*-
"""B == 1 (bx == by == 1) 上，语义格 closed-attr-global-scan 与
suffix-attrlocal-global-scan / full-attr-global-scan 的逐元素比对。

只读。用例来源 = 本地 519 条语料（build/check_v211/cases/case%03d.txt，
由 build/check_v211/mk_cases.py 从 tools/radius_hostsim.py 的 DRIVER rng 序原样导出）。
"""
import hashlib
import os
import sys

ROOT = r"D:\cann_gcc_2026_mfg"
sys.path.insert(0, os.path.join(ROOT, "tools"))
import numpy as np  # noqa: E402
import radius_ref as R  # noqa: E402

CASES = os.path.join(ROOT, "build", "check_v211", "cases")
OUTD = os.path.join(ROOT, "build", "v173bug")
NORMD = os.path.join(OUTD, "_norm")
CELL_A = "closed-attr-global-scan"        # v202-faithful / v173 / v210 的格
CELL_B = "suffix-attrlocal-global-scan"   # v115 的格
CELL_C = "full-attr-global-scan"          # v169-fullscan 的格（全量窗 [0,n) + 全局 j==i）


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def load_case_tolerant(idx):
    """读 case 文件；dump 对空 x/y 缓冲区写的是 '-' 占位符（fromhex 会炸），
    把它换成空串（= 0 字节 payload，与 m==0 / n==0 一致）后再走 radius_ref.load_case。"""
    path = os.path.join(CASES, "case%03d.txt" % idx)
    txt = open(path, encoding="utf-8").read()
    lines = txt.split("\n")
    if "-" in [ln.strip() for ln in lines]:
        fixed = ["".join([]) if ln.strip() == "-" else ln for ln in lines]
        os.makedirs(NORMD, exist_ok=True)
        p2 = os.path.join(NORMD, "case%03d.txt" % idx)
        with open(p2, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(fixed))
        load_case_tolerant.norm.append(idx)
        path = p2
    return R.load_case(path)


load_case_tolerant.norm = []


class Tee(object):
    """同时写 stdout 与 UTF-8 日志文件（PowerShell 的 > 重定向是 UTF-16，不能用）。"""

    def __init__(self, path):
        self.f = open(path, "w", encoding="utf-8", newline="\n")

    def write(self, s):
        self.f.write(s)
        try:
            sys.__stdout__.write(s)
        except UnicodeEncodeError:
            sys.__stdout__.write(s.encode("ascii", "replace").decode("ascii"))

    def flush(self):
        self.f.flush()


def main():
    sys.stdout = Tee(os.path.join(OUTD, "b1_cellcmp.log"))
    for nm in (CELL_A, CELL_B, CELL_C):
        if nm not in R.MATRIX_NAMES:
            raise SystemExit("语义格名不存在: %s" % nm)

    rows = []
    with open(os.path.join(CASES, "index.tsv"), encoding="utf-8") as f:
        for ln in f:
            t = ln.rstrip("\n").split("\t")
            if len(t) < 11:
                continue
            rows.append(dict(idx=int(t[0]), tag=t[1], n=int(t[2]), m=int(t[3]),
                             d=int(t[4]), k=int(t[5]), ign=int(t[6]), fp16=int(t[7]),
                             r=float.fromhex(t[8]), bx=int(t[9]), by=int(t[10])))
    rows.sort(key=lambda r: r["idx"])
    print("index.tsv 用例数 = %d" % len(rows))
    print("tools/radius_ref.py md5 = %s" % md5(os.path.join(ROOT, "tools", "radius_ref.py")))
    print("cellA=%s  cellB=%s  cellC=%s" % (CELL_A, CELL_B, CELL_C))

    stat = dict(total=0, b1=0, b1_ab_same=0, b1_ab_diff=0,
                b1_ac_same=0, b1_ac_diff=0, b1_empty=0)
    bad = []
    detail = []
    bxne = 0
    for r in rows:
        path = os.path.join(CASES, "case%03d.txt" % r["idx"])
        c = load_case_tolerant(r["idx"])
        bx = len(c.ptr_x) - 1
        by = len(c.ptr_y) - 1
        if bx != r["bx"] or by != r["by"]:
            raise SystemExit("case%03d: index.tsv 的 bx/by 与文件不一致 %s/%s vs %s/%s"
                             % (r["idx"], r["bx"], r["by"], bx, by))
        stat["total"] += 1
        if not (bx == 1 and by == 1):
            if bx != by:
                bxne += 1
            continue
        stat["b1"] += 1
        ga = R.golden(c, CELL_A)
        gb = R.golden(c, CELL_B)
        gc = R.golden(c, CELL_C)
        if ga.shape != gb.shape or ga.shape != gc.shape:
            raise SystemExit("case%03d: 形状不一致 %s/%s/%s"
                             % (r["idx"], ga.shape, gb.shape, gc.shape))
        if ga.shape[1] == 0:
            stat["b1_empty"] += 1
        same_ab = bool(np.array_equal(ga, gb))
        same_ac = bool(np.array_equal(ga, gc))
        nab = int((ga != gb).sum())
        nac = int((ga != gc).sum())
        if same_ab:
            stat["b1_ab_same"] += 1
        else:
            stat["b1_ab_diff"] += 1
            bad.append(("A!=B", r["idx"], nab))
        if same_ac:
            stat["b1_ac_same"] += 1
        else:
            stat["b1_ac_diff"] += 1
            bad.append(("A!=C", r["idx"], nac))
        detail.append((r["idx"], r["tag"], r["n"], r["m"], r["d"], r["k"], r["ign"],
                       r["fp16"], ga.shape[1], nab, nac))

    print()
    print("=== 结果（B == 1 语料）===")
    print("总用例数                         = %d" % stat["total"])
    print("B == 1 (bx==1 且 by==1) 用例数   = %d" % stat["b1"])
    print("  其中 E == 0（空输出）          = %d" % stat["b1_empty"])
    print("  closed-attr-global-scan  ==  suffix-attrlocal-global-scan : 相同 %d 条 / 不同 %d 条"
          % (stat["b1_ab_same"], stat["b1_ab_diff"]))
    print("  closed-attr-global-scan  ==  full-attr-global-scan        : 相同 %d 条 / 不同 %d 条"
          % (stat["b1_ac_same"], stat["b1_ac_diff"]))
    print("bx != by 的用例数（B!=1 的一类） = %d" % bxne)
    print("'-' 占位符规范化过的用例 = %d 条 %s"
          % (len(load_case_tolerant.norm), load_case_tolerant.norm[:20]))

    if bad:
        print("\n!!! 反例：")
        for kind, idx, n in bad:
            print("   %s  case%03d  差 %d 个元素" % (kind, idx, n))
    else:
        print("\n无任何反例（501 条 B==1 全部逐元素相同）" if stat["b1"] == 501
              else "\n无任何反例（%d 条 B==1 全部逐元素相同）" % stat["b1"])

    with open(os.path.join(OUTD, "b1_cellcmp.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("idx\ttag\tn\tm\td\tk\tign\tfp16\tE\tdiff_AB\tdiff_AC\n")
        for t in detail:
            f.write("%d\t%s\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\n"
                    % (t[0], t[1], t[2], t[3], t[4], t[5], t[6], t[7], t[8], t[9], t[10]))
    print("\n逐条明细 -> build/v173bug/b1_cellcmp.tsv")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
