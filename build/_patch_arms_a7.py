# -*- coding: utf-8 -*-
"""Wire the A7 arm (mimic eigh: AIV_ONLY + block_dim=20) into entry_arms.sh."""
import io

P = r'D:\cann_gcc_2026_mfg\build\devlab\entry_arms.sh'
s = io.open(P, encoding='utf-8').read()

s = s.replace(
    '    A6) patch_kernel A0; patch_host sched ;;',
    '    A6) patch_kernel A0; patch_host sched ;;\n    A7) patch_kernel A7; patch_host 20 ;;')

s = s.replace('for arm in A0 A1 A2 A3 A4 A5 A6; do', 'for arm in A0 A1 A2 A3 A4 A5 A6 A7; do')

old_tail = 'echo "      A0-A1   = 我们代码真活的价（判题机上已知 ≈9.0 µs）；A6 vs A0 = SetScheduleMode(1) 的价。"'
new_tail = ('echo "      A0-A1   = 我们代码真活的价（判题机上已知 ≈9.0 µs）；A6 vs A0 = SetScheduleMode(1) 的价；"\n'
            'echo "      A7 vs A1 = 核数 40->20 + AIV_ONLY 的价（= 上届早退那发读到 3.6~4.1 µs 的配置）。"')
s = s.replace(old_tail, new_tail)

io.open(P, 'w', encoding='utf-8').write(s)
print('A7 in apply:', 'A7) patch_kernel A7' in s)
print('loop        :', 'A0 A1 A2 A3 A4 A5 A6 A7' in s)
print('tail note   :', 'A7 vs A1' in s)
print('bytes       :', len(s))
