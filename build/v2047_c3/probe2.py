# -*- coding: utf-8 -*-
"""探针升级：记录 core0 前 8 个 tile 的 (qq, nh, cntq0, mcnt)。"""
import io

P = 'ops/radius/v2047-c3-fp16/op_kernel/radius.cpp'
t = io.open(P, encoding='utf-8', newline='').read()

A = '''#ifdef C3DBG42
                        if (g_c3dbg_n < 1) {
                            g_c3dbg[0] = na;      g_c3dbg[1] = al;    g_c3dbg[2] = mcnt;
                            g_c3dbg[3] = mcntH;   g_c3dbg[4] = nh;    g_c3dbg[5] = selv4[0];
                            g_c3dbg[6] = selv4[1]; g_c3dbg[7] = cntq0; g_c3dbg[8] = qq;
                            g_c3dbg[9] = nvu;     g_c3dbg[10] = t;    g_c3dbg[11] = 1;
                        }
#endif'''
B = '''#ifdef C3DBG42
                        if (g_c3dbg_n < 8 && a.bid == 0) {   // 只记第一个核
                            const long long k4 = g_c3dbg_n * 4;
                            g_c3dbg[k4 + 0] = qq;
                            g_c3dbg[k4 + 1] = nh;
                            g_c3dbg[k4 + 2] = cntq0;
                            g_c3dbg[k4 + 3] = (long long)mcnt;
                            ++g_c3dbg_n;
                        }
                        g_c3dbg[40] = g_c3dbg_n;
#endif'''

assert t.count(A) == 1
t = t.replace(A, B)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('ok; CRLF =', io.open(P, 'rb').read().count(b'\r\n'))
