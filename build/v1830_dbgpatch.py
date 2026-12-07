# -*- coding: utf-8 -*-
# 临时：往 v1830 臂里加"诊断 dump"（只在 V1830_BIN_TRACE 下），把内部数组借 g_ab_ok/g_ab_gate 吐出来
#   mode=bin  ⇒ 表：g_ab_ok[b]=basv[b]（b 0..24）、g_ab_gate[b]=cntb[b]（桶容量，b 0..23）
#   mode=sidx ⇒ Sid 点号：g_ab_ok[b]=Sid[b]>>2、g_ab_gate[b]=Sid[40+b]>>2  ⇒ 一次看 80 项
#   只有 core 0 写，避免 20 个核互相覆盖
import io
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = ROOT + r'\ops\radius\v1830-c6bin2\op_kernel\radius.cpp'
BAK = ROOT + r'\build\_bak_radius.cpp'

MODE = sys.argv[1] if len(sys.argv) > 1 else 'bin'

if MODE == 'revert':
    s = io.open(BAK, encoding='utf-8', newline='').read()
    io.open(SRC, 'w', encoding='utf-8', newline='\n').write(s)
    print('reverted from backup')
    sys.exit(0)

s = io.open(BAK, encoding='utf-8', newline='').read()
old = '''#if V1830_BIN_TRACE
    g_ab_ok[g_ab_core] = 1;      // 本核真的建完表并进入查询（AGENTS ⑳）
#endif'''
assert s.count(old) == 1, s.count(old)
if MODE == 'bin':
    body = '''    if (g_ab_core == 0) {
        for (int32_t b = 0; b <= (int32_t)NB1; ++b) { g_ab_ok[b] = basv[b]; }
        for (int32_t b = 0; b < (int32_t)NB1; ++b) { g_ab_gate[b] = cntb[b]; }
    }'''
else:
    body = '''    if (g_ab_core == 0) {
        for (int32_t b = 0; b < 40; ++b) {
            g_ab_ok[b]   = (int)(id1.GetValue((uint32_t)b));
            g_ab_gate[b] = (int)(Sid.GetValue((uint32_t)b) >> 2);
        }
    }'''
new = old.replace('    g_ab_ok[g_ab_core] = 1;      // 本核真的建完表并进入查询（AGENTS ⑳）\n', '')
new = new.replace('#endif', body + '\n#endif')
s = s.replace(old, new, 1)
io.open(SRC, 'w', encoding='utf-8', newline='\n').write(s)
print('dump installed: %s' % MODE)
