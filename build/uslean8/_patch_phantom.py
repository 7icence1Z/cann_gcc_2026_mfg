# -*- coding: utf-8 -*-
"""审计：`get` 里有多少来自 `#if defined(FPGATE_LAND)` 的本地补丁 Cast（逐 lane 标量 = 幻影）。
做法：把那三段的 `GetValue` 换成裸读 `src.p[k]` 并单独计数 ⇒ 剩下的 `get` 才是真机也会有的标量读。"""
import io

p = 'build/uslean8/vsprobe.py'
s = io.open(p, encoding='utf-8', newline='').read()

# 1) DECL
anc = "    'static long long g_vs_mte2_issue=0; static long long g_at1=-1; '"
assert s.count(anc) == 1
s = s.replace(anc, anc + "\n"
              "    'static long long g_ph_i64=0, g_ph_i32=0, g_ph_fma=0; '")

# 2) CORE_PAIRS 追加三个幻影锚点
seed = "CORE_PAIRS = [\n"
assert s.count(seed) == 1
add = (
    "    # [v2475 审计] `#if defined(FPGATE_LAND)` 的本地补丁 Cast / MulAddDst：逐 lane 标量 = **幻影**\n"
    "    ('for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }',\n"
    "     'for (int32_t k = 0; k < count; ++k) { ++g_ph_i64; dst.SetValue((uint32_t)k, (int64_t)src.p[k]); }'),\n"
    "    ('for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }',\n"
    "     'for (int32_t k = 0; k < count; ++k) { ++g_ph_i32; dst.SetValue((uint32_t)k, (int32_t)src.p[k]); }'),\n"
    "    ('        const float v = s0.GetValue(k) * s1.GetValue(k);\\n'\n"
    "     '        dst.SetValue(k, dst.GetValue(k) + v);',\n"
    "     '        const float v = s0.p[k] * s1.p[k]; ++g_ph_fma;\\n'\n"
    "     '        dst.SetValue(k, dst.p[k] + v);'),\n")
s = s.replace(seed, seed + add)

# 3) 打印
anchor = "    '    fprintf(stderr, \"M2 setv="
assert s.count(anchor) == 1
s = s.replace(anchor,
              "    '    fprintf(stderr, \"PH i64=%lld i32=%lld fma=%lld\\n\",\\n'\n"
              "    '            g_ph_i64, g_ph_i32, g_ph_fma);\\n'\n" + anchor)

# 4) run_case 收集
a2 = "ln.startswith('MK ') or ln.startswith('M2 '):"
assert s.count(a2) == 1
s = s.replace(a2, "ln.startswith('MK ') or ln.startswith('M2 ') or ln.startswith('PH '):")

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok', len(s.encode()), 'CR', s.count('\r'))
