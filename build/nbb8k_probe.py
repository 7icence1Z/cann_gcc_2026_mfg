# -*- coding: utf-8 -*-
"""nbb8k_probe.py —— v2458-nbb8k 的**薄身覆盖探针**（新建脚本，不改任何既有脚本）。

为什么需要它：
  `build/v2202_suite/run_suite.py` 的 c1 用例是 `n = 8192`，被 `RadiusSmallDirect` 入口闸
  `n <= 2048`（radius.cpp L2330）拒掉 ⇒ **本地 34 例里 c1 一次都没进薄身**；只有 c7 的
  `n = 1025` 真跑（`al=1088, as=1280`）。而本包唯一变量的生效点是 `as`：
      Tb = min(4, NBB/as)，父包 NBB=4096，本包 NBB=7168
      n=1025 ⇒ as=1280：父 Tb=3 / 本 Tb=4；n=8192 ⇒ 两包都不进。
  ⇒ 判题形状（反解 al≈1.5~1.7k）在本地**零覆盖**。本脚本补四个 `n` 点，把
  `as ∈ {1536, 1792, 2048}` 三档与 `tl = rem*as` 的**恰好填满掩码（7168 bit）**都压一遍。

用法：python -X utf8 -B build/nbb8k_probe.py <包名> [<包名> ...]
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v2202_suite'))
import run_suite as RS      # noqa: E402

# (name, n, m, D, k, r, dtype, ign, same, hf, bx, by, bns)
# 全部 bx=1 ∧ by=1（`!seg`）⇒ 走薄身；D=3 取 c1/c7 的 75/8/6.0。
PROBE_CASES = [
    ('probe-n1536-d3k8-f32', 1536, 75, 3, 8, 6.0, 'f32', 0, False, 400, 1, 1, (1, 20)),
    ('probe-n1792-d3k8-f32', 1792, 75, 3, 8, 6.0, 'f32', 0, False, 400, 1, 1, (1, 20)),
    ('probe-n1792-d3k8-f16', 1792, 75, 3, 8, 6.0, 'f16', 0, False, 400, 1, 1, (1, 20)),
    ('probe-n2048-d3k8-f32', 2048, 75, 3, 8, 6.0, 'f32', 0, False, 400, 1, 1, (1, 20)),
    ('probe-n1536-d2k8-f16', 1536, 40, 2, 8, 6.0, 'f16', 0, False, 400, 1, 1, (1, 20)),
]

# 三个 as 档的预期（打印出来与实测 PASS/FAIL 对照）：
#   n=1536 ⇒ al=1536 as=1536 : 父 Tb=2(tl=3072)  本 Tb=4(tl=6144)
#   n=1792 ⇒ al=1792 as=1792 : 父 Tb=2(tl=3584)  本 Tb=4(tl=7168) ← 掩码恰好填满
#   n=2048 ⇒ al=2048 as=2048 : 父 Tb=2(tl=4096)  本 Tb=3(tl=6144) ← 机制不触发档


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    print('薄身覆盖探针：as 三档 + 掩码恰好填满。用例 %d 条。' % len(PROBE_CASES))
    rc = 0
    for pkg in argv[1:]:
        RS.CASES = PROBE_CASES      # 只覆盖模块级用例表，其余逻辑一字未改
        r = RS.main(['nbb8k_probe.py', pkg])
        if r:
            rc = r
    return rc


if __name__ == '__main__':
    sys.exit(main(sys.argv))
