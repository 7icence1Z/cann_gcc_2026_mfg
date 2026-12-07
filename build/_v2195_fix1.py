# -*- coding: utf-8 -*-
import io

p = 'ops/radius/v2195-c4-batchtail/op_kernel/radius.cpp'
t = io.open(p, encoding='utf-8', newline='').read()
BT = chr(96)
subs = [
    ('//   本包把槽**按查询切片**：查询 tq 独占 ' + BT + 'u.hits[tq*96, tq*96+96)' + BT,
     '//   本包把槽**按查询切片**：查询 tq 独占 ' + BT + 'u.hits[tq*as, tq*as+as)' + BT),
    ('//   （96 lane × 4 B = 384 B = 12 × 32 B ⇒ 槽基址恒 32 B 对齐），于是',
     '//   （槽宽 as = al ≥ nh ⇒ gather 一定落在本查询自己的槽内；as 是 64 的倍数\n'
     '                    //    ⇒ 槽基址 tq*as*4 恒 256 B 对齐，远严于 32 B 红线），于是'),
    ('//     ① 批首一次铺 ' + BT + 'nb*96' + BT + ' lane（一次 ' + BT + 'Duplicate' + BT
     + ' + 一次 ' + BT + 'PipeBarrier<PIPE_V>' + BT + '）',
     '//     ① 批首一次铺 ' + BT + 'w = nb*as' + BT + ' lane（一次 ' + BT + 'Duplicate' + BT
     + ' + 一次 ' + BT + 'PipeBarrier<PIPE_V>' + BT + '），\n'
     '                    //        ' + BT + 'w' + BT + ' 覆盖 [0, w) ⊇ 每个槽的前 96 lane'
     ' ⇒ 逐查询那 96-lane 哨兵预填自动成立'),
    ('//     ' + BT + 'nb*96 <= pcap' + BT + ' ∧ ' + BT + '2*nb*kk8 <= pcap' + BT + ' —— 槽区与批尾 ' + BT + 'row64' + BT,
     '//     ' + BT + 'nb*as <= pcap' + BT + ' ∧ ' + BT + '2*nb*kk8 <= pcap' + BT + ' —— 槽区与批尾 ' + BT + 'row64' + BT),
]
for a, b in subs:
    n = t.count(a)
    print(n, a[:56].replace('\n', ' '))
    assert n == 1, a
    t = t.replace(a, b)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('ok', len(t))
