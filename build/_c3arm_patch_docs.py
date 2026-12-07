# -*- coding: utf-8 -*-
"""把「成对路在门禁里真跑」的直接证据补进 NOTES 与报告（只用 write 工具写，避开 PowerShell 反引号转义）。"""
import io

NL = '\n'
BT = '`'


def rep(p, a, b):
    t = io.open(p, encoding='utf-8', newline='').read()
    assert t.count(a) == 1, (p, t.count(a), a[:60])
    io.open(p, 'w', encoding='utf-8', newline='\n').write(t.replace(a, b))
    print(p, 'ok', len(open(p, 'rb').read()))


old_notes = ('（' + BT + 'c3-d2k64-f16 b1 PASS' + BT + ' / ' + BT + 'csr-c3-d2k64-f16 b40 PASS' + BT +
             ' 两条都真跑成对路：' + BT + 'nq = 33 ≥ 2' + BT + '、' + BT + 'segGate = 33×64 = 2112 ≤ 4096' + BT +
             ' ⇒ ' + BT + 'tq2 = true' + BT + '。）')

new_notes = (NL.join([
    '成对路**在门禁里真跑**的证据：把 ' + BT + 'c3-d2k64-f16' + BT + ' 的用例原样（' +
    BT + 'n=4097, m=33, k=64, fp16, r=6.0, bn=1' + BT + '）送进插桩：',
    '',
    BT * 3,
    '[c3-suite] n=4097 m=33 k=64 r=6.0 bn=1  PASS',
    '  ARM    进臂 GridScan<,true> call=1 ok=1   <,false> callf=0 okf=0',
    '  RGN    查询=33 qbase段=1 点块=3 内层对=3 命中=70 burst=1 空槽填=0',
    '  TQ2    成对迭代=48(48/核) 成对排空=48(48/核) 阶段S处理=96(96/核)',
    BT * 3,
    '',
    '（3 块 × floor(33/2)=16 批 = 48 批 ✓，3 个尾对 ✓，' + BT + 'cmp_gold' + BT + ' PASS ✓。）',
    '',
    '⚠️ ' + BT + 'csr-c3-d2k64-f16 b40' + BT + ' **不是**这条路的证据：那格 ' + BT + 'csr=40' + BT +
    '，' + BT + 'RadiusGridScan' + BT + ' 压根不进。',
]))

old_rpt = ('（含 ' + BT + 'c3-d2k64-f16 b1 PASS' + BT + '、' + BT + 'csr-c3-d2k64-f16 b40 PASS' + BT +
           ' —— 该用例 ' + BT + 'nq=33' + BT + '、' + BT + '33×64=2112 ≤ 4096' + BT + ' ⇒ 成对路**真跑**）。')

new_rpt = (NL.join([
    '（' + BT + 'c3-d2k64-f16 b1 PASS' + BT + '。把该用例原样送插桩 ⇒ ' + BT + '成对迭代=48' + BT +
    '（3 块 × 16 批）、' + BT + '48' + BT + ' 次成对排空、' + BT + '96' + BT + ' 次阶段 S，' +
    BT + 'cmp_gold' + BT + ' PASS ⇒ 成对路**在门禁里真跑**。',
    '⚠️ ' + BT + 'csr-c3-d2k64-f16 b40' + BT + ' 不算证据：那格 ' + BT + 'csr=40' + BT +
    '，' + BT + 'RadiusGridScan' + BT + ' 不进。）',
]))

rep(r'ops\radius\v2401-c3grid\NOTES.md', old_notes, new_notes)
rep(r'build\c3arm_REPORT.md', old_rpt, new_rpt)
print('done')
