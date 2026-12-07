# -*- coding: utf-8 -*-
"""给 build/v2270_c6run.py 加两条**只进测试 TU**的探针：
  KWBATCH = 走 gST 合并写的批次数；KWFALL = 其中因 qi 不连续退回逐行臂的批次。
用法：python -B build\\v2270_addprobe.py
"""
import io
P = r'build\v2270_c6run.py'
s = io.open(P, encoding='utf-8', newline='').read()

# 1) 在 core = headc + fnc 之后插探针（该行是本文件里的 build_tu 尾部）
anchor = (
"    core = headc + fnc\n"
)
assert s.count(anchor) == 1, s.count(anchor)
probe = (
"    # [v2270 probe] 只进测试 TU：统计合并臂批次数与回退次数\n"
"    _p1 = '                    bool kwCont = false;'\n"
"    assert core.count(_p1) == 1, 'kwCont 锚点 %d' % core.count(_p1)\n"
"    core = core.replace(_p1, _p1 + '\\n'\n"
"        '                    if (kW && (!kScal)) { fprintf(stderr, \"KWBATCH\\\\n\"); }')\n"
"    _p2 = '                                kwCont = false; break;'\n"
"    assert core.count(_p2) == 1, 'kwfall 锚点 %d' % core.count(_p2)\n"
"    core = core.replace(_p2, '                                fprintf(stderr, \"KWFALL\\\\n\"); ' + _p2.strip())\n"
)
s = s.replace(anchor, anchor + probe)

# 2) 让 run() 把 KW* 行也打出来
f_old = "                if dbg_print or 'C6DBG' in ln or 'CANARY' in ln:"
f_new = "                if dbg_print or 'C6DBG' in ln or 'CANARY' in ln or 'KW' in ln:"
assert s.count(f_old) == 1, s.count(f_old)
s = s.replace(f_old, f_new)

# 3) 统计并汇报
stat_anchor = "            if raw is None:"
assert s.count(stat_anchor) == 1
s = s.replace(stat_anchor,
"            if err:\n"
"                _b = err.count('KWBATCH'); _f = err.count('KWFALL')\n"
"                print('   KWSTAT batch=%d fall=%d' % (_b, _f))\n"
"            if raw is None:")

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('probe added')
