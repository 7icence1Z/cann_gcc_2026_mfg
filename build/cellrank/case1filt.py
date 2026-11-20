# -*- coding: utf-8 -*-
"""cellrank/case1filt —— 用例 1 真实拓扑（bx>1, by==1）上的硬筛子。

依据链（全部来自 build/shotlog.tsv 真机读数，见 REPORT §10）：
  * v125(closed+global, seg=(ign!=0)) Pass 用?1；v173(closed+global, seg 无门控) WA ?
    => 用例 1 的 ignore_same_index == 0
  * v151(closed+global, seg=(by>1)) Pass 用?1；v173 WA
    => 用例 1 的 by <= 1
  * v173 Wa 而 v115 Pass => 用例 1 不是单批 => bx > 1
  * v115 在 bx>1,by=1 下 seg=(bx>1)=1，窗口 [px[0],N)=[0,N)，yb=py[0]=0
    => 用例 1 上 golden == 全量窗 [0,N) + 剔除失效

所以判据 (i') 改成：候选格必须与 baseline 在 **bx>1, by==1** 的用例上逐元素全同。
by==1 时 attr≡attrlocal（jself=i），suffix≡full（px[0]=0），jframe global≡local（py[0]=0）
=> 这条筛子只留 window in {full,suffix} × order=scan，天然剔掉 closed-* 与 *-dist-*。
"""
import importlib.util
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SPEC = importlib.util.spec_from_file_location(
    "ref_api", os.path.join(ROOT, "tools", "ref_api.py"))
ref = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ref)

BASE = "suffix-attrlocal-global-scan"


def main():
    cfgs = [
        dict(bx=2, n=600, m=150, d=2, r=1.0, ign=False),
        dict(bx=3, n=900, m=150, d=2, r=1.0, ign=False),
        dict(bx=4, n=800, m=150, d=3, r=0.8, ign=True),
        dict(bx=2, n=600, m=150, d=2, r=1.0, ign=True),
        dict(bx=2, n=600, m=40, d=2, r=1.4, ign=False),
    ]
    NSEED = 6
    names = ref.MATRIX_NAMES
    cells = {nm: 0 for nm in names}
    tot = 0
    for ci, c in enumerate(cfgs):
        for s in range(NSEED):
            case = ref.gen_case(seed=7000000 + 100000 * ci + s,
                                n=c["n"], m=c["m"], d=c["d"], k=32, r=c["r"],
                                bx=c["bx"], by=1, ignore_same=c["ign"], dtype="f32")
            g = np.asarray(ref.golden(case, BASE)).reshape(-1)
            tot += int(g.size)
            for nm in names:
                h = np.asarray(ref.golden(case, nm)).reshape(-1)
                cells[nm] += int((g == h).sum())
    rows = []
    for nm in names:
        agree = cells[nm] / float(tot)
        rows.append((agree, nm))
    rows.sort(reverse=True)
    out = {"base": BASE, "elements": tot, "cfgs": cfgs, "nseed": NSEED,
           "rows": [{"cell": nm, "agree": a} for a, nm in rows]}
    with open(os.path.join(HERE, "case1filt.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("[case1filt] baseline=%s  elements=%d  (bx>1, by==1, %d cfgs x %d seeds)"
          % (BASE, tot, len(cfgs), NSEED))
    print("%-34s %8s  %s" % ("cell", "agree", "verify"))
    for a, nm in rows:
        print("%-34s %8.5f  %s" % (nm, a, "PASS" if abs(a - 1.0) < 1e-12 else "reject"))
    surv = [nm for a, nm in rows if abs(a - 1.0) < 1e-12]
    print("\nsurvivors = %d / %d" % (len(surv), len(rows)))
    for nm in surv:
        print("   ", nm)
    return 0


if __name__ == "__main__":
    sys.exit(main())
