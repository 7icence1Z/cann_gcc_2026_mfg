# -*- coding: utf-8 -*-
"""把 c5arm_probe.py 的锚点升到 v2402（ExactFast 带 cbase / 新增 RadiusCellExact4 / 计数 f4,f4ok）。
按行号手术，不做长字面匹配。"""
import io

P = 'build/c5arm_probe.py'
src = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in src
L = src.split('\n')

# ---- 1) 声明：加 g_c_f4, g_c_f4ok（原第 44 行） ----
i = next(k for k, t in enumerate(L) if 'g_c_ex_used=0, g_c_hitget=0' in t)
print('decl line %d: %s' % (i + 1, L[i]))
L[i] = ("    '   g_c_ex_used=0, g_c_hitget=0, g_c_pad=0, g_c_tail=0, g_c_rows_hits=0,\\n'\n"
        "    '   g_c_f4=0, g_c_f4ok=0;\\n'")

# ---- 2) DUMP：加 f4/f4ok ----
i = next(k for k, t in enumerate(L) if 'hitget=%lld pad=%lld tail=%lld' in t)
print('dump fmt line %d: %s' % (i + 1, L[i]))
L[i] = L[i].replace('tail=%lld\\n', 'tail=%lld f4=%lld f4ok=%lld\\n')
j = next(k for k, t in enumerate(L) if 'g_c_ex_used, g_c_hitget, g_c_pad, g_c_tail);' in t)
print('dump args line %d: %s' % (j + 1, L[j]))
L[j] = L[j].replace('g_c_tail);', 'g_c_tail, g_c_f4, g_c_f4ok);')

# ---- 3) 相位 4 锚点：新签名带 cbase，并把 excall/exnq/exused 计数挂到入口 ----
i = next(k for k, t in enumerate(L) if t.strip().startswith("('") and 'int first, int nq, int used) {' in t)
assert 'const int al' in L[i + 1], L[i + 1]
print('phase4 anchor at %d..%d' % (i + 1, i + 4))
A4 = [
    r"    # 相位 4：精确复核（只认 ExactFast；v2402 起签名多一个候选基址 cbase）",
    r"    ('int first, int nq, int used, int cbase) {\n'",
    r"     '    const int al = (used+63)&~63;',",
    r"     'int first, int nq, int used, int cbase) {\n'",
    r"     '    g_ph=4; ' + _cnt('g_c_ex_call') + _cnt('g_c_ex_nq', 'nq') + _cnt('g_c_ex_used', 'used') +",
    r"     'const int al = (used+63)&~63;', 1),",
]
L[i:i + 4] = A4

# ---- 4) 旧"精确调用"锚点整块换成 Exact4 入口 + 成功计数 ----
i = next(k for k, t in enumerate(L) if 'RadiusCellExactFast<DD>(a,u,epoch,first,nq,used);' in t)
# 往前吃掉注释行，往后到该元组结束的 "),"
s0 = i - 1 if L[i - 1].strip().startswith('#') else i
s1 = i
while not L[s1].rstrip().endswith('),'):
    s1 += 1
print('old ex-call block %d..%d' % (s0 + 1, s1 + 1))
for k in range(s0, s1 + 1):
    print('   ', L[k])
EX4 = [
    r"    # [v2402] 空间四分入口 / 成功计数（f4-f4ok = 退回单表的次数）",
    r"    ('int first, int nq, int used) {\n    if (DD != 3 || nq < 12',",
    r"     'int first, int nq, int used) {\n    ' + _cnt('g_c_f4') + 'if (DD != 3 || nq < 12', 1),",
    r"    ('    return true;\n}\n\ntemplate<int DD, bool FP16>\n'",
    r"     '__aicore__ inline void RadiusCellGroup(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,',",
    r"     '    ' + _cnt('g_c_f4ok') + 'return true;\n}\n\ntemplate<int DD, bool FP16>\n'",
    r"     '__aicore__ inline void RadiusCellGroup(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,', 1),",
]
L[s0:s1 + 1] = EX4

# ---- 5) 打印全量 CNT 一行（含 f4/f4ok） ----
i = next(k for k, t in enumerate(L) if '[逐原语/核]' in t)
print('print anchor line %d: %s' % (i + 1, L[i]))
L[i:i] = ["            print('    [CNT] ' + ' '.join('%s=%d' % (k2, v2) for k2, v2 in cnt.items()))"]

out = '\n'.join(L)
assert '\r' not in out
io.open(P, 'w', encoding='utf-8', newline='\n').write(out)
print('\nwritten bytes', len(out.encode('utf-8')))
print('f4 refs', out.count('g_c_f4'), '| cbase sig', out.count('int used, int cbase)'))
