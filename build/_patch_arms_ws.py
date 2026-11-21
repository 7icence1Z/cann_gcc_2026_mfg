# -*- coding: utf-8 -*-
"""Add workspace arms A9/A10 (empty kernel + workspace != 0) -- correct patcher for the real patch_host body."""
import io

P = r'D:\cann_gcc_2026_mfg\build\devlab\entry_arms.sh'
s = io.open(P, encoding='utf-8').read()

# 1) header doc
old_doc = '#   A8 = A0 + GetSystemCycle() 打点'
assert old_doc in s
s = s.replace(old_doc,
              '#   A9 = A1 + workspace=33817600  （**复刻上届 3.90 µs 那发"带大 workspace"的形态**；我们历来强制 0）\n'
              '#   A10= A1 + workspace=4096     （小非零：区分"只要 >0 就行"还是"要很大"）\n'
              + old_doc, 1)

# 2) patch_host: add the ws branch after the sched branch
old_br = """elif mode == 'sched':
    h, n = re.subn(pat, 'context->SetBlockDim(block_dim);\\n        context->SetScheduleMode(1);', h, count=1)
    if n != 1:
        sys.exit('NO_SETBLOCKDIM')
    print('host armed SetScheduleMode(1)')"""
assert old_br in s, 'sched branch not found'
new_br = old_br + """
elif mode in ('ws16m', 'ws4k'):
    val = '33817600' if mode == 'ws16m' else '4096'
    if h.count('currentWorkspace[0] = 0;') != 1:
        sys.exit('NO_WS_ZERO_LINE')
    h = h.replace('currentWorkspace[0] = 0;', 'currentWorkspace[0] = %s;' % val)
    print('host armed workspace=%s' % val)"""
s = s.replace(old_br, new_br, 1)

# 3) apply table + defaults
s = s.replace('    A8) patch_kernel A8; patch_host 0 ;;',
              '    A8) patch_kernel A8; patch_host 0 ;;\n'
              '    A9) patch_kernel A1; patch_host ws16m ;;\n'
              '    A10) patch_kernel A1; patch_host ws4k ;;', 1)
s = s.replace('ARMS=${*:-A0 A1 A2 A3 A4 A5 A6 A7 A8}', 'ARMS=${*:-A0 A1 A2 A3 A4 A5 A6 A7 A8 A9 A10}', 1)
s = s.replace("# $1 = 0(原样) | 1(block_dim=1) | 20(block_dim=20) | sched(SetScheduleMode(1))",
              "# $1 = 0(原样) | 1(block_dim=1) | 20(block_dim=20) | sched(SetScheduleMode(1)) | ws16m/ws4k(workspace)", 1)

io.open(P, 'w', encoding='utf-8').write(s)
print('ws16m branch :', "mode in ('ws16m', 'ws4k')" in s)
print('A9 apply     :', 'A9) patch_kernel A1' in s)
print('default list :', 'A7 A8 A9 A10}' in s)
print('bytes        :', len(s))
