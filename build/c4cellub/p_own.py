import io

P = 'build/c4cellub/snippet_ub2d.hpp'
L = io.open(P, encoding='utf-8', newline='').read().split('\n')


def find(pat, start=0):
    for i in range(start, len(L)):
        if pat in L[i]:
            return i
    raise AssertionError('not found: ' + pat)


# 1) 在点盒(外扩)之后补一套「查询归属盒」：闭左开右，相邻核用逐位相同的表达式定边界 ⇒ 恰好一个属主
i = find('if (my == gy - 1) { hi1 = RADIUS_CUB_BIG; }')
assert L[i + 1].strip() == '}', (i + 1, L[i + 1])   # if (gy > 1) 的右括号
ins = [
    '        // ---- 查询归属盒：闭左开右。相邻核算边界用的是逐位相同的表达式 ⇒ 每个查询恰好一个属主，',
    '        //      消除相邻瓦片「双写同一行、谁后写谁赢」的竞态（这才是 3 个缺失槽位的根因）。',
    '        //      点盒仍是瓦片外扩 rr 的闭盒（覆盖属主查询的整个球）。----',
    '        const float ql0 = (mx == 0) ? -RADIUS_CUB_BIG : (xmn + (float)mx * st0);',
    '        const float qh0 = (mx == gx - 1) ? RADIUS_CUB_BIG : (xmn + (float)(mx + 1) * st0);',
    '        const float ql1 = (my == 0) ? -RADIUS_CUB_BIG : (ymn + (float)my * st1);',
    '        const float qh1 = (my == gy - 1) ? RADIUS_CUB_BIG : (ymn + (float)(my + 1) * st1);',
]
L[i + 2:i + 2] = ins

# 2) 标量尾段也用归属盒（向量段是外扩超集，属主判定以标量为准）
j = find('if (px >= lo0 && px <= hi0 && py >= lo1 && py <= hi1) {')
L[j] = L[j].replace('if (px >= lo0 && px <= hi0 && py >= lo1 && py <= hi1) {',
                    'if (px >= ql0 && px < qh0 && py >= ql1 && py < qh1) {')

# 3) 逐查询：先做属主判定，非属主跳过（由邻核负责）
k = find('const float q1 = u.qc1.GetValue((uint32_t)t);')
assert 'q1 = u.qc1' in L[k], L[k]
L[k + 1:k + 1] = ['                if (!(q0 >= ql0 && q0 < qh0 && q1 >= ql1 && q1 < qh1)) { continue; }']

io.open(P, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
print('patched: ownership box at lines', i + 1, j + 1, k + 1)
