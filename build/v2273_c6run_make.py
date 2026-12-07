# -*- coding: utf-8 -*-
"""v2273 专用：`v2270_c6run.py` 的容错副本。

v2270 的探针块无条件要求 `kwCont` / `kwfall` 两个锚点，而 **v2272 已把 ② 整块删掉**
（`kwCont` 标记随之消失）⇒ 原脚本对 v2272/v2273 直接 AssertionError。
本副本把该块改成「锚点存在才注入」，其余逐字不动（既有脚本 `v2270_c6run.py` 属冻结区，不再改）。
"""
import io
import os

_src = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v2270_c6run.py'),
               encoding='utf-8', newline='').read()

_OLD = '''    _p1 = '                    bool kwCont = false;'
    assert core.count(_p1) == 1, 'kwCont 閿氱偣 %d' % core.count(_p1)
    core = core.replace(_p1, _p1 + '\\n'
        '                    if (kW && (!kScal)) { fprintf(stderr, "KWBATCH\\\\n"); }')
    _p2 = '                                kwCont = false; break;'
    assert core.count(_p2) == 1, 'kwfall 閿氱偣 %d' % core.count(_p2)
    core = core.replace(_p2, '                                fprintf(stderr, "KWFALL\\\\n"); ' + _p2.strip())'''

_NEW = '''    # [v2273] `kwCont` 探针在 v2272 起已随 ② 消失 ⇒ 有则注入、无则跳过（其余探针不变）
    _p1 = '                    bool kwCont = false;'
    if core.count(_p1) == 1:
        core = core.replace(_p1, _p1 + '\\n'
            '                    if (kW && (!kScal)) { fprintf(stderr, "KWBATCH\\\\n"); }')
    _p2 = '                                kwCont = false; break;'
    if core.count(_p2) == 1:
        core = core.replace(_p2, '                                fprintf(stderr, "KWFALL\\\\n"); ' + _p2.strip())'''

assert _src.count(_OLD) == 1, 'v2270_c6run 锚点块未命中（%d）' % _src.count(_OLD)
_src = _src.replace(_OLD, _NEW)

_out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v2273_c6run.py')
if os.path.abspath(__out) != os.path.abspath(__file__):
    io.open(_out, 'w', encoding='utf-8', newline='\n').write(_src)
    print('wrote', _out, len(_src))
