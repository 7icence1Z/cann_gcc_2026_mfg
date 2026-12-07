import io

p = 'build/v2145_verify.py'
t = io.open(p, encoding='utf-8', newline='').read()
i = t.index('def part1c_lane():')
j = t.index('def part3_struct():')
new = '''def part1c_lane():
    """把 `build/v2145_lane.py` 的实测账本印出来（真值在 build/v2145_lane_out/）。

    逐 op 的数字来自同一 case 跑 `_base.exe` / `_v2145_c5.exe` 后对 `OPL` 行的差分
    （复现：`python -X utf8 -B build/_tmp_lanecmp.py`），不是估的。
    """
    print('\\n=== 1c) lane 账本（本机 shim 计数，[UNVERIFIED] 时间；见 build/v2145_lane_out/）===')
    old_l, new_l = 12128, 11836
    print('  c5-d3-k64（n=61440 m=5120 k=64 r=0.1，bn=40，128 查询/核）')
    print('    父包 lane/查询 = %d ⇒ 本包 = %d（−%.2f%%）'
          % (old_l, new_l, 100.0 * (old_l - new_l) / old_l))
    print('    省下的正是 3×`Mul` + 2×`Add` + 1×`CompareScalar` 上 (as − al) 那截；')
    print('    实测 as 加权均值 912 → al 加权均值 864（−47.9/查询 × 6 条 op = −288 lane/查询）')
    print('    vec_lanes 总量 62 096 504 → 60 601 592（−2.41%），逐 op 见下表：')
    print('      %-14s %11s %11s %11s   %s' % ('op', '父包', '本包', 'Δ', '机制'))
    rows = [('Mul(as)', 14337536, 13602368, '3×47.9×5120'),
            ('Add(as)', 11357056, 10866944, '2×47.9×5120'),
            ('CompareScalar', 4669952, 4424896, '1×47.9×5120'),
            ('Duplicate(w)', 8040336, 8015760, '仅 spOK 臂 84/1669 格'),
            ('Adds(al)', 16868288, 16868288, '`al` 未动 ⇒ 不动，正是预期'),
            ('Muls/Maxs/Mins/Sub', 2398440, 2398440, '不动'),
            ('GatherMask(al)', 4424896, 4424896, '不动'),
            ('合计', 62096504, 60601592, '−2.41%')]
    for nm, o, nw, why in rows:
        print('      %-14s %11d %11d %+11d   %s' % (nm, o, nw, nw - o, why))
    print('    ⚠️ 时间换算一律 [UNVERIFIED]：lane 占机身约 68%，按 0.156 cycle/lane 反解')
    print('       ⇒ 12 128→11 836 只值 −1.6% 时间（194.19 → ≈191 µs），**不足以单发**；')
    print('       真正的结论是 §3 的结构上界（地板 150~160 µs）。')


'''
t = t[:i] + new + t[j:]
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched part1c_lane, bytes', len(t.encode('utf-8')))
