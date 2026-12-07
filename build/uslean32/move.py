# -*- coding: utf-8 -*-
"""把 lean 臂的定义搬进 [CORE-BEGIN..CORE-END]（本地门禁只编译这一段），
并保持 kernel 入口的挂点仍在（真机走入口，本地走路由器）。"""
import hashlib, io, os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
KER = os.path.join(ROOT, 'ops', 'radius', 'v2446-uslean32', 'op_kernel', 'radius.cpp')

S0 = '// ===== [v2446-uslean32] D=3 小 shape 的 lean 机身'
S1 = '\ntemplate <typename DT_X, bool SMALL_US, bool USE_CSR>\n__global__ __aicore__ void radius('
ANCH = ('\ntemplate <int DD, bool FP16, bool SMALL_US = false, bool USE_CSR = false>\n'
        '__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n')

s = io.open(KER, 'r', encoding='utf-8', newline='').read()
assert '\r' not in s
i0 = s.index(S0)
i1 = s.index(S1)
block = s[i0:i1]
assert block.rstrip().endswith('return true;\n}'), block[-80:]
core_end = s.index('// ======== [CORE-END] ========')
assert i1 > core_end, '定义本来就在 core 外，符合预期'
s = s[:i0] + s[i1 + 1:]
assert s.count(ANCH) == 1, s.count(ANCH)
s = s.replace(ANCH, '\n' + block + ANCH, 1)
assert '\r' not in s
io.open(KER, 'w', encoding='utf-8', newline='\n').write(s)
b = s.encode('utf-8')
print('bytes', len(b), 'md5', hashlib.md5(b).hexdigest())
print('core_end', s.index('// ======== [CORE-END] ========'),
      'func_pos', s.index(S0))
assert s.index(S0) < s.index('// ======== [CORE-END] ========')
print('func inside core: OK')
