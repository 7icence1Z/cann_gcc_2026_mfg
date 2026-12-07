# -*- coding: utf-8 -*-
# 由 `build/v2089_gate/drv2089.cpp` 生成 `build/v2092_gate/drv2092.cpp`：
# **只**替换 `-D..._MPROBE` 下那一行 PROBE 打印（换成 v2092 的计数器），其余逐字节不动。
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v2089_gate', 'drv2089.cpp')
DST = os.path.join(HERE, 'drv2092.cpp')

OLD = r'''#ifdef V2089_MPROBE
    fprintf(stderr, "PROBE q=%lld fast=%lld t2grp=%lld t2q=%lld t2hit=%lld g16=%lld g8=%lld g4=%lld g1=%lld\n",
            g_p289_q, g_p289_fast, g_p289_t2grp, g_p289_t2q, g_p289_t2hit,
            g_p289_g16, g_p289_g8, g_p289_g4, g_p289_g1);
#endif'''

NEW = r'''#ifdef V2092_MPROBE
    fprintf(stderr, "PROBE q=%lld fast=%lld t1q=%lld t1hit=%lld t2grp=%lld t2q=%lld t2hit=%lld t3grp=%lld t3q=%lld t3hit=%lld slowq=%lld slowchunk=%lld short=%lld ev=%lld\n",
            g_p292_q, g_p292_fast, g_p292_t1q, g_p292_t1hit, g_p292_t2grp, g_p292_t2q, g_p292_t2hit,
            g_p292_t3grp, g_p292_t3q, g_p292_t3hit, g_p292_slowq, g_p292_slowchunk, g_p292_short,
            g_p292_ev);
#endif'''

s = io.open(SRC, encoding='utf-8', newline='').read()
if s.count(OLD) != 1:
    raise SystemExit('PROBE 段命中 %d 次' % s.count(OLD))
s = s.replace(OLD, NEW)
s = s.replace('drv2089', 'drv2092')
s = s.replace('\r\n', '\n').replace('\r', '\n')
io.open(DST, 'w', encoding='utf-8', newline='\n').write(s)
print('%s  %d B  CRLF=%d' % (DST, len(s.encode('utf-8')), s.count('\r\n')))
