# -*- coding: utf-8 -*-
"""把 v280-secondhalf 的探针从"前半区"改成"后半区"（唯一语义改动），并更新注释。"""
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v280-secondhalf\op_kernel\radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t, 'kernel 里有 CR'

lines = t.split('\n')


def find(sub, tag):
    hits = [i for i, l in enumerate(lines) if sub in l]
    assert len(hits) == 1, '%s: 命中 %d 次' % (tag, len(hits))
    return hits[0]


# 1) 顶部总说明（v279 的整段）
i_top = find('[v279] 相对 v278-portfolio', 'top-comment')
print('TOP[%d]=%s' % (i_top, lines[i_top]))

# 2) struct 里的 probe 注释
i_probe_field = find('[v279] 剖分探针', 'probe-field')
print('FIELD[%d]=%s' % (i_probe_field, lines[i_probe_field]))

# 3) 块注释起点 / if (probe)
i_blk = find('// [v279] 剖分探针：命中/空槽的', 'blk-start')
i_if = find('if (probe) {', 'if-probe')
print('BLK[%d..%d)  ' % (i_blk, i_if))
for k in range(i_blk, i_if + 4):
    print('   %d| %s' % (k + 1, lines[k]))
