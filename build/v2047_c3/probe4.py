# -*- coding: utf-8 -*-
"""探针 v4：把复核用到的 4 个量全部记下来（c0/c1/y0/y1/r2，定点 1e6）。"""
import io

KP = 'ops/radius/v2047-c3-fp16/op_kernel/radius.cpp'
k = io.open(KP, encoding='utf-8', newline='').read()

A = '''#ifdef C3DBG42
                            if (a.bid == 0 && g_c3dbg[48] == 0 && t == 0 && r < 6) {
                                g_c3dbg[12 + r * 4 + 0] = (long long)li;
                                g_c3dbg[12 + r * 4 + 1] = (long long)(uint32_t)d2i.GetValue((uint32_t)(li >> 1u));
                                g_c3dbg[12 + r * 4 + 2] = okc ? 1 : 0;
                                if (r == 5) { g_c3dbg[48] = 1; }
                            }
#endif'''
B = '''#ifdef C3DBG42
                            if (a.bid == 0 && g_c3dbg[60] == 0 && t == 0 && r < 6) {
                                const long long b8 = 12 + r * 8;
                                g_c3dbg[b8 + 0] = (long long)li;
                                g_c3dbg[b8 + 1] = (long long)(uint32_t)d2i.GetValue((uint32_t)(li >> 1u));
                                g_c3dbg[b8 + 2] = okc ? 1 : 0;
                                g_c3dbg[b8 + 3] = (long long)(c0.GetValue(li) * 1000000.0f);
                                g_c3dbg[b8 + 4] = (long long)(c1.GetValue(li) * 1000000.0f);
                                g_c3dbg[b8 + 5] = (long long)(y0v[t] * 1000000.0f);
                                g_c3dbg[b8 + 6] = (long long)(y1v[t] * 1000000.0f);
                                g_c3dbg[b8 + 7] = (long long)(a.r2 * 1000000.0f);
                                if (r == 5) { g_c3dbg[60] = 1; }
                            }
#endif'''
assert k.count(A) == 1
k = k.replace(A, B)
io.open(KP, 'w', encoding='utf-8', newline='\n').write(k)

TP = 'build/v2047_c3/test_c3_fp16.py'
t = io.open(TP, encoding='utf-8', newline='').read()
A2 = '''            for (int z = 0; z < 6; ++z) {
                std::printf("  cand%d li=%lld d2raw=%lld okc=%lld\\n", z,
                    dbgv[t*64+12+z*4+0], dbgv[t*64+12+z*4+1], dbgv[t*64+12+z*4+2]);
            }'''
B2 = '''            for (int z = 0; z < 6; ++z) {
                const int b8 = 12 + z * 8;
                std::printf("  cand%d li=%lld d2raw=%lld okc=%lld c0=%lld c1=%lld y0=%lld y1=%lld r2=%lld\\n", z,
                    dbgv[t*64+b8+0], dbgv[t*64+b8+1], dbgv[t*64+b8+2], dbgv[t*64+b8+3],
                    dbgv[t*64+b8+4], dbgv[t*64+b8+5], dbgv[t*64+b8+6], dbgv[t*64+b8+7]);
            }'''
assert t.count(A2) == 1, t.count(A2)
t = t.replace(A2, B2)
io.open(TP, 'w', encoding='utf-8', newline='\n').write(t)
print('ok')
