# -*- coding: utf-8 -*-
"""cellrank/c1topo —— 造 bx>1 & by==1 & ign==0 的用例（= v173 反推出的用例 1 拓扑），
用来做内核级逐字节对拍：v173(closed+attr) vs v178(closed+attrlocal)。

预期：ign==0 时剔除是 no-op，两个包必须逐字节相同 ⇒ v178 在用例 1 上读数必等于 v173。
反证：若两包字节不同，说明我的拓扑推断有误。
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
    specs = [
        # (bx, n, m, d, r, ign)
        (2, 600, 150, 2, 1.0, False),
        (3, 900, 150, 2, 1.0, False),
        (4, 800, 150, 3, 0.8, False),
        (2, 600, 150, 2, 1.0, True),   # 对照组：ign=1 时两包**应该**不同
    ]
    for i, (bx, n, m, d, r, ign) in enumerate(specs):
        c = ref.gen_case(seed=991100 + i, n=n, m=m, d=d, k=32, r=r,
                         bx=bx, by=1, ignore_same=ign, dtype="f32")
        p = os.path.join(HERE, "c1_%d.json" % i)
        ref.dump_case(c, p)
        print("wrote c1_%d.json  bx=%d by=1 n=%d m=%d d=%d r=%.1f ign=%s"
              % (i, bx, n, m, d, r, ign))
    return 0


if __name__ == "__main__":
    sys.exit(main())
