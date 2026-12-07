import io

p = r'ops/radius/v1310-c3slot/op_kernel/radius.cpp'
t = io.open(p, encoding='utf-8', newline='').read()

old2 = (
    '                                    // (2) 头段 ≤3 槽标量补齐：把槽指针 cntq 顶到 4 的倍数\n'
    '                                    // [v1310 · 唯一变量] 量化粒度 4 槽(32 B) → 8 槽(64 B)：见 NOTES §2\n'
)
new2 = (
    '                                    // (2) 头段 ≤7 槽标量补齐：把槽指针 cntq 顶到 8 的倍数\n'
    '                                    // [v1310 · 唯一变量] 量化粒度 4 槽(32 B) → 8 槽(64 B)，理由见 NOTES §2：\n'
    '                                    //   ① Cast 的 **src** `sel[done]` 必须 32 B 对齐 ⇒ done ≡ 0 (mod 8)；\n'
    '                                    //   ② 落点特征宽度未知（32/64/128 B）⇒ 长度取 64 B 整数倍即可免疫。\n'
)

old3 = (
    '                                    // (3) 主体 = 4 槽一组向量写。`t = q*kk + cntq` 在这里必是 4 的倍数\n'
    '                                    //     （行首 q*kk 因 a.k%4==0 是 4 的倍数，cntq 刚被顶到 4 的倍数）\n'
    '                                    //     ⇒ t*8 B 恒为 32 B 的倍数 ⇒ 落点合法。4 槽 x 8 B = 32 B = 一个写粒度单位。\n'
)
new3 = (
    '                                    // (3) 主体 = 8 槽一组向量写。`t = q*kk + cntq` 在这里是 8 的倍数\n'
    '                                    //     （行首 q*kk 因 a.k%4==0 只是 4 的倍数 ⇒ 由 (2) 把 cntq 顶到 8 的倍数补足）\n'
    '                                    //     ⇒ t*8 B 恒为 64 B 的倍数；源 `sel[done]` 同理 32 B 对齐。\n'
)

old4 = '                                    // (4) 尾段 ≤3 槽标量\n'
new4 = '                                    // (4) 尾段 ≤7 槽标量\n'

for o, n in ((old2, new2), (old3, new3), (old4, new4)):
    c = t.count(o)
    assert c == 1, (c, o[:70])
    t = t.replace(o, n)

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('comments patched, lines =', len(t.split('\n')))
