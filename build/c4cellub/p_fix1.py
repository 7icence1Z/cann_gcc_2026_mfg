"""删掉残留的旧探针碎片（从 'u.hi.SetValue((uint32_t)t, (int32_t)u.xhj' 起到 // DBGPROBE 之前）。"""
import io

P = 'build/c4cellub/snippet_ub2d.hpp'
L = io.open(P, encoding='utf-8', newline='').read().split('\n')
s = [k for k, x in enumerate(L) if 'u.xhj.GetValue((uint32_t)t))' in x]
assert len(s) == 1, s
s = s[0]
e = [k for k, x in enumerate(L) if k > s and '// DBGPROBE' in x]
assert e and e[0] - s < 24, (s, e)
del L[s:e[0]]
io.open(P, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
print('deleted lines', s + 1, '-', e[0])
