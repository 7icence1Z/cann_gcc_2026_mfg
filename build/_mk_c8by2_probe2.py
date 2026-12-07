# -*- coding: utf-8 -*-
"""给 build/c8by2_count_check.py 再加两条**函数内**探针（ENT/BAT），定位 c8 的 gmsk 2×。
新脚本，非门禁；只改仪器生成物，不改 kernel。"""
import io

p = 'build/c8by2_count_check.py'
t = io.open(p, encoding='utf-8', newline='').read()

anchor = "PROBE_HOOKS = '// (call probes injected into core/tail text)\\n'"
assert t.count(anchor) == 1, 'anchor'
add = r'''
# ---- 函数内探针：ENT（每次 RadiusSmallDirect 入口）/ BAT（每个查询批）----
_e1 = 'const int32_t  tot8i = (int32_t)tot8;'
_e2 = 'const int32_t asw = (int32_t)as;'
assert core.count(_e1) == 1, 'e1'
assert core.count(_e2) == 1, 'e2'
_ent = (' printf("ENT qs0=%lld qs1=%lld nq=%lld n=%lld al=%u as=%u tot8=%lld kk8=%lld'
        ' seg=%d bx=%lld by=%lld m=%lld k=%lld\\n",'
        ' (long long)qs0, (long long)qs1, (long long)nq, (long long)n, al, as,'
        ' (long long)tot8, (long long)kk8, (int)a.seg, (long long)a.bx, (long long)a.by,'
        ' (long long)a.m, (long long)a.k);')
_bat = (' printf("BAT q0=%lld qcur=%lld qseg=%lld rem=%d tl=%d\\n",'
        ' (long long)q0, (long long)qcur, (long long)qseg, rem, tl);')
core = core.replace(_e1, _e1 + _ent).replace(_e2, _e2 + _bat)
assert core.count('printf("ENT') == 1 and core.count('printf("BAT') == 1, 'inject'
'''
t = t.replace(anchor, add.strip('\n') + '\n')
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('ok bytes=%d' % len(t))
