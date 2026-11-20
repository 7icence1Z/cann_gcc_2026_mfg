# -*- coding: utf-8 -*-
"""cellrank/diag181 —— sen_0 上 v115 / v181 / 自写参考 的逐槽差异。"""
import importlib.util
import io
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "build", "cellrank"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import verify181 as V   # 复用 golden_impl / load_bin / run_kernel

PKG115 = os.path.join("ops", "radius", "v115-suffixlocal", "op_kernel", "radius.cpp")
PKG181 = os.path.join("ops", "radius", "v181-pxlookup", "op_kernel", "radius.cpp")


def main():
    tag = "sen_0"
    case_path = os.path.join(HERE, "%s.json" % tag)
    spec = importlib.util.spec_from_file_location("ref_api", os.path.join(ROOT, "tools", "ref_api.py"))
    ref = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ref)
    c = ref.gen_case(seed=992300, n=40, m=20, d=2, k=4, r=0.5, bx=2, by=4,
                     ignore_same=False, dtype="f32")
    x = np.asarray(c.x, dtype=np.float32)
    y = np.asarray(c.y, dtype=np.float32)
    px = np.asarray(c.ptr_x, dtype=np.int64)
    py = np.asarray(c.ptr_y, dtype=np.int64)
    print("px =", px, " py =", py, " n=", x.shape[0], " m=", y.shape[0], " k=", c.k)

    k = int(c.k)
    m = y.shape[0]
    g115 = V.golden_impl(x, y, px, py, 0.5, k, False, pxwin=False)
    g181 = V.golden_impl(x, y, px, py, 0.5, k, False, pxwin=True)
    k115 = V.load_bin(V.run_kernel(PKG115, case_path, os.path.join(HERE, "d115_%s.bin" % tag)), m, k)
    k181 = V.load_bin(V.run_kernel(PKG181, case_path, os.path.join(HERE, "d181_%s.bin" % tag)), m, k)

    print("\n%-3s %-28s %-28s %-28s %-28s" % ("i", "ref(v115规则)", "kernel v115", "ref(v181规则)", "kernel v181"))
    for i in range(m):
        s = i * k
        def fmt(arr):
            return str(list(arr[1, s:s + k]))
        print("%-3d %-28s %-28s %-28s %-28s" % (i, fmt(g115), fmt(k115), fmt(g181), fmt(k181)))

    print("\nref(v115) vs kernel(v115) 不同元素 =", int((g115 != k115).sum()))
    print("ref(v181) vs kernel(v181) 不同元素 =", int((g181 != k181).sum()))
    print("ref(v115) vs ref(v181)   不同元素 =", int((g115 != g181).sum()))
    print("kernel(v115) vs kernel(v181) 不同元素 =", int((k115 != k181).sum()))


if __name__ == "__main__":
    main()
