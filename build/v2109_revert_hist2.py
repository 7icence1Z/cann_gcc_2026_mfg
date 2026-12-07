
import io, sys
PKG = r'ops/radius/v2109-c5-qtail-hist2/op_kernel/radius.cpp'
PAR = r'ops/radius/v2104-combo-c3c6-csr/op_kernel/radius.cpp'
cur = io.open(PKG, 'r', encoding='utf-8', newline='').read().split('\n')
par = io.open(PAR, 'r', encoding='utf-8', newline='').read().split('\n')

def find(lines, pred, what):
    hits = [i for i, s in enumerate(lines) if pred(s)]
    if len(hits) != 1:
        print('ANCHOR-FAIL %s hits=%d %r' % (what, len(hits), hits[:5])); sys.exit(1)
    return hits[0]

# parent originals (1-based -> 0-based slice)
P_C3  = par[4013:4028]            # L4014..L4028 点组阶段 3
P_Q3  = par[4094:4108]            # L4095..L4108 查询组阶段 3
assert '阶段 3' in P_C3[0] and 'RadiusCsrPrefixVec' in P_C3[-1], P_C3[0]
assert P_Q3[0].startswith('    Duplicate(u.qAcc') and 'RadiusCsrPrefixVec' in P_Q3[-1], P_Q3[0]

ops = []
# (1) 删掉 HIST2 落点块
i0 = find(cur, lambda s: s.startswith('    // ===== [v2109 · HIST2] ') and 'h2' not in s and '落点' in s, 'place-start')
i1 = find(cur, lambda s: s.strip() == '(void)o;', 'place-end')
ops.append((i0, i1, [], 'place'))
# (2) 删掉 gP2/gQ2 三行
j0 = find(cur, lambda s: 'GlobalTensor<float> gP2, gQ2;' in s, 'g2-decl')
ops.append((j0, j0 + 2, [], 'g2'))
# (3) 点组阶段 3 还原
k0 = find(cur, lambda s: s.startswith('    // ================= 阶段 3：两级 40'), 'p-start')
k1 = find(cur, lambda s: s.strip() == 'RadiusCsrPrefixVec<DD>(u, u.cAcc, u.hrow, u.cOff, u.cMy, u.cTot, C);', 'p-end')
ops.append((k0, k1, P_C3, 'pt3'))
# (4) 查询组阶段 3 还原
m0 = find(cur, lambda s: 'HIST2] 查询组' in s, 'q-start')
m1 = find(cur, lambda s: s.strip() == 'RadiusCsrPrefixVec<DD>(u, u.qAcc, u.hrow, u.qOff, u.qMy, u.qTot, C);', 'q-end')
ops.append((m0, m1, P_Q3, 'qt3'))

ops.sort()
prev = -1
for (a, b, rep, tag) in ops:
    if a <= prev:
        print('ORDER-FAIL', tag); sys.exit(1)
    prev = b
out = []
last = 0
for (a, b, rep, tag) in ops:
    assert a >= last
    out += cur[last:a] + list(rep)
    last = b + 1
    print('  %-6s 替换/删除行 [%d..%d] -> %d 行' % (tag, a + 1, b + 1, len(rep)))
out += cur[last:]
txt = '\n'.join(out)
data = txt.encode('utf-8')
io.open(PKG, 'w', encoding='utf-8', newline='\n').write(txt)
print('  bytes=%d  CR=%d  lines=%d' % (len(data), data.count(b'\r'), len(out)))
for bad in ['gP2', 'gQ2', 'h2Off', 'h2B', 'hBs', 'HIST2', 'syncAll();                                    // #2b']:
    n = txt.count(bad)
    print('  residual %-10s = %d' % (bad, n))
