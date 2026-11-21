# -*- coding: utf-8 -*-
"""Add arm A8 = full kernel + GetSystemCycle() stamps (in-kernel body time).

Why: on the judge we can only ever get two numbers (empty 9.163 / full 18.163), so we
have never known how much of the 18 µs is *inside* the kernel body vs outside it.
The previous project ran this exact idiom on 910B (`stamps[0] = GetSystemCycle();` with
`__gm__ int64_t*`), and our devlab driver prints out[0] / out[m*K] on its `R0 i0:` /
`R1 i0:` lines -> the two stamps come back for free, no new harness.

Stamps: out[0] = cycle at kernel entry, out[m*k] = cycle just before exit.
Block 0 only (a same-address GM store from 40 cores would create the very
"同地址访问冲突" head overhead we are measuring).
"""
import io

P = r'D:\cann_gcc_2026_mfg\build\devlab\entry_arms.sh'
s = io.open(P, encoding='utf-8').read()

# 1) header doc
s = s.replace(
    '#   A7 = A1 + KERNEL_TYPE_AIV_ONLY + block_dim=20     （**复刻上届 eigh 早退那发 = 判题机 3.6~4.1 µs 的配置**）',
    '#   A7 = A1 + KERNEL_TYPE_AIV_ONLY + block_dim=20     （**复刻上届 eigh 早退那发 = 判题机 3.6~4.1 µs 的配置**）\n'
    '#   A8 = A0 + GetSystemCycle() 打点（out[0]=进核, out[m*k]=出核，仅 block 0）\n'
    '#        ⇒ 把 18 µs 拆成「核内体」与「核外（派发/收尾）」；driver 的 R0 i0 / R1 i0 行会把两个戳打出来。')

# 2) kernel patcher: A8 branch
old_tail = """if arm == 'A7':
    n = s.count('KERNEL_TYPE_MIX_AIV_1_0')
    if n == 0:
        sys.exit('NO_MIX_AIV_TOKEN')
    s = s.replace('KERNEL_TYPE_MIX_AIV_1_0', 'KERNEL_TYPE_AIV_ONLY')
    print('MIX_AIV_1_0 -> AIV_ONLY x%d' % n)"""
new_tail = """if arm == 'A7':
    n = s.count('KERNEL_TYPE_MIX_AIV_1_0')
    if n == 0:
        sys.exit('NO_MIX_AIV_TOKEN')
    s = s.replace('KERNEL_TYPE_MIX_AIV_1_0', 'KERNEL_TYPE_AIV_ONLY')
    print('MIX_AIV_1_0 -> AIV_ONLY x%d' % n)
if arm == 'A8':
    # entry stamp right after the tiling macro
    s = s[:m.end()] + '\\n    const int64_t __cyc_in = GetSystemCycle();\\n' + s[m.end():]
    # exit stamp right after op.Process();  (last line of the kernel entry function)
    pos = s.index('op.Process();')
    pos = s.index('\\n', pos) + 1
    s = s[:pos] + (
        '    if (GetBlockIdx() == 0) {\\n'
        '        __gm__ int64_t* __st = reinterpret_cast<__gm__ int64_t*>(out);\\n'
        '        __st[0] = __cyc_in;\\n'
        '        __st[(int64_t)tiling_data.m * (int64_t)tiling_data.k] = GetSystemCycle();\\n'
        '    }\\n') + s[pos:]
    print('armed cycle stamps (entry after tiling, exit after op.Process())')"""
assert old_tail in s
s = s.replace(old_tail, new_tail)

# 3) apply table
s = s.replace('    A7) patch_kernel A7; patch_host 20 ;;',
              '    A7) patch_kernel A7; patch_host 20 ;;\n    A8) patch_kernel A8; patch_host 0 ;;')

# 4) default arm list
s = s.replace('ARMS=${*:-A0 A1 A2 A3 A4 A5 A6 A7}', 'ARMS=${*:-A0 A1 A2 A3 A4 A5 A6 A7 A8}')

# 5) tail reading note
s = s.replace('echo "      A7 vs A1 = AIV_ONLY + 20 核的价；A0-A1 = 我们代码真活的价；A6 vs A0 = SetScheduleMode(1) 的价。"',
              'echo "      A7 vs A1 = AIV_ONLY + 20 核的价；A0-A1 = 我们代码真活的价；A6 vs A0 = SetScheduleMode(1) 的价；"\n'
              'echo "      A8: 看 driver 的 R0 i0 / R1 i0 首元素 = (进核 cycle, 出核 cycle)，除以 1.803e9 得核内体时间。"')

io.open(P, 'w', encoding='utf-8').write(s)
print('A8 in patcher :', "if arm == 'A8'" in s)
print('A8 in apply   :', 'A8) patch_kernel A8' in s)
print('A8 in default :', 'A0 A1 A2 A3 A4 A5 A6 A7 A8' in s)
print('bytes         :', len(s))
