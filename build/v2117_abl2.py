# -*- coding: utf-8 -*-
import io, os, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2116-t29-combo', 'op_kernel', 'radius.cpp')
OUT = os.path.join(ROOT, 'build', 'v2117_probe_out')
lines = io.open(SRC, encoding='utf-8', newline='').read().split('\n')
def patch(name, edits):
    L = list(lines)
    for (ln, old, new) in edits:
        i = ln - 1
        assert old in L[i], (name, ln, old, L[i])
        L[i] = L[i].replace(old, new)
    p = os.path.join(OUT, 'abl_%s.cpp' % name)
    io.open(p, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
    print('wrote', p)
# D: 阶段 5 的**批循环体**一次不进（保留池装填 / 排池 / 逐格准备）
patch('no_qloop', [(4656, 'int32_t q = 0;', 'int32_t q = qm;')])
# E: 只跳过排池（保留池装填与批循环）
patch('no_sort', [(4635, 'if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }',
                   'if (false) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }')])
