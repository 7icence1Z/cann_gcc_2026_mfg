# -*- coding: utf-8 -*-
"""c4sel_c5probe：补一格**DD=3 / fp16** 的单元臂（cells 臂）探针。

为什么需要：
  `build/c4sel_count.py` 的两格（c4-n24025 / c6-n15232）都是 **DD=2 + fp32**。
  判题 8 格里走单元臂的是 c4/c5/c6；按 shape 普查（D=3 行 {1,5,7}、fp16 行 {3,5,7,8}），
  **c5 是唯一在单元臂里跑 DD=3 的判题格**。本机没有 c5 fixture ⇒ 五发在 DD=3 上的**运行**
  行为此前只有"编译过显式实例化"这一条。本脚本把 `c4sel_count.py` 的整套栈（`run_suite` +
  插桩）原样借来，只换用例。

读数要看 `[LOCAL] poolg`：**`poolg == 0` 说明单元臂没跑，本探针对该包无信息**（报告里必须写明）。
c5 的真实 `n/m` 未测出（`FACTS` §0.3）⇒ 取 n=60000（`n ∈ [57344,65536)`）/ m=5100（`m ≈ 5.1e3`）
/ D=3 / fp16 / k=64 / r=6.0。

用法：python -X utf8 -B build/c4sel_c5probe.py [包名 ...]   （默认只跑基线）
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKGS = [a for a in sys.argv[1:]] or ['v2335-us4-fma']
sys.argv = ['c4sel_c5probe.py']          # 别让被导入的模块从 argv 里读包名
spec = importlib.util.spec_from_file_location('c4sel_count', os.path.join(HERE, 'c4sel_count.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

m.CASES = [
    ('c5probe-n60000-m5100-d3-k64-f16', 60000, 5100, 3, 64, 6.0, 'f16', 0, False, 0.0),
]

for p in PKGS:
    m.PKG = p
    print('\n' + '#' * 100)
    print('# PKG = %s   (c5 形状探针: n=60000 m=5100 DD=3 fp16 k=64 r=6.0, bn=40)' % p)
    print('#' * 100)
    try:
        m.main()
    except SystemExit as e:
        print('[abort] %s' % e)
