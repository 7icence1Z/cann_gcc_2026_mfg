#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build/_halffuzz/all.py —— 一条命令重跑全部四步并自检产物。

    python build/_halffuzz/all.py

依次执行：
  1. run_half.py    g++ 编译 half.cpp → 运行 → half_out.txt（并检查 65536 行 / 纯 LF / ASCII）
  2. cmp_half.py    与 numpy 逐位对拍 → cmp_out.txt / cmp_summary.json / diffs_*.txt
  3. exact_check.py 用精确有理数独立验证"数学正确" → exact_out.txt / exact_summary.json
  4. f16_sweep.py   [-1,1] 随机 f16 的"踩雷率" → f16_sweep_out.txt
  5. d2_order.py    d2 累加精度/顺序 是否与 numpy 参考同构 → d2_order_out.txt
  6. verify_lf.py   所有文本产物的 LF / 控制字符自检
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STEPS = ['run_half.py', 'cmp_half.py', 'exact_check.py', 'f16_sweep.py', 'd2_order.py',
         'verify_lf.py']
ENV = dict(os.environ)
ENV['PYTHONIOENCODING'] = 'utf-8'


def main():
    fails = []
    for s in STEPS:
        print('\n' + '#' * 78)
        print('# %s' % s)
        print('#' * 78)
        p = subprocess.run([sys.executable, os.path.join(HERE, s)], cwd=os.path.dirname(HERE),
                           env=ENV)
        if p.returncode != 0:
            fails.append((s, p.returncode))
    print('\n' + '=' * 78)
    if fails:
        print('FAILED: %s' % fails)
        return 1
    print('ALL STEPS OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
