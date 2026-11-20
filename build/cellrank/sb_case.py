# -*- coding: utf-8 -*-
"""cellrank/sb_case —— 造 3 个**单批**用例 dump 成 json，给 io 模式对拍用。

用途：证明 v173 在单批（= 用例 1 的拓扑：bx == by == 1）上与 v115 **逐位相同**。
单批下 [px[0], px[1]) == [0, N)，且 j == i 与 (j-0) == (i-0) 是同一件事，
所以两包在单批上应当给出完全一样的字节。
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SPEC = importlib.util.spec_from_file_location(
    "ref_api", os.path.join(ROOT, "tools", "ref_api.py"))
ref = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ref)


def main():
    out = []
    # 用例 1 的真实形态近似：M×K 到千级、d=2/3、r=1.0、ign=0
    specs = [
        dict(seed=880101, n=600, m=75, d=2, k=32, r=1.0, ignore_same=False),
        dict(seed=880102, n=600, m=75, d=3, k=32, r=0.8, ignore_same=False),
        dict(seed=880103, n=600, m=75, d=2, k=32, r=0.9, ignore_same=True),
    ]
    for i, kw in enumerate(specs):
        c = ref.gen_case(bx=1, by=1, dtype="f32", **kw)
        p = os.path.join(HERE, "sb%d.json" % i)
        ref.dump_case(c, p)
        out.append(p)
        print("wrote", p, "n=%d m=%d d=%d k=%d ign=%s"
              % (kw["n"], kw["m"], kw["d"], kw["k"], kw["ignore_same"]))
    print("OK", len(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
