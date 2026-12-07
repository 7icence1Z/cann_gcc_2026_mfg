# -*- coding: utf-8 -*-
"""探针 v5：撤掉 okc=true 的短路；把**一个**候选（core0 第一个 tile 的 r==0）的复核量全记下来。
   注意：tiles 记录占 0..31，所以本记录从 32 起，避免互相覆盖（v3/v4 就是踩了这个）。"""
import io

KP = 'ops/radius/v2047-c3-fp16/op_kernel/radius.cpp'
k = io.open(KP, encoding='utf-8', newline='').read()

# 1) 撤掉短路
A1 = '''
                                okc = true;   // C3TEST: band disabled, measure mask-only'''
assert k.count(A1) == 1
k = k.replace(A1, '')

# 2) 换成 v5 探针
A2 = '''#ifdef C3DBG42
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
#endif
'''
assert k.count(A2) == 1
B2 = '''#ifdef C3DBG42
                            if (r == 0 && g_c3dbg[62] == 0) {
                                g_c3dbg[32] = (long long)li;
                                g_c3dbg[33] = (long long)t;
                                g_c3dbg[34] = (long long)al;
                                g_c3dbg[35] = (long long)(c0.GetValue(li) * 1000000.0f);
                                g_c3dbg[36] = (long long)(c1.GetValue(li) * 1000000.0f);
                                g_c3dbg[37] = (long long)(y0v[t] * 1000000.0f);
                                g_c3dbg[38] = (long long)(y1v[t] * 1000000.0f);
                                g_c3dbg[39] = (long long)(a.r2 * 1000000.0f);
                                g_c3dbg[40] = okc ? 1 : 0;
                                g_c3dbg[41] = (long long)(uint32_t)d2i.GetValue((uint32_t)(li >> 1u));
                                g_c3dbg[42] = (long long)r2LoBits;
                                g_c3dbg[43] = (long long)na;
                                g_c3dbg[62] = 1;
                            }
#endif
'''
k = k.replace(A2, B2)
io.open(KP, 'w', encoding='utf-8', newline='\n').write(k)

# 3) 打印端
TP = 'build/v2047_c3/test_c3_fp16.py'
t = io.open(TP, encoding='utf-8', newline='').read()
i = t.index('            for (int z = 0; z < 6; ++z) {')
j = t.index('            break;', i)
new = '''            std::printf("  ONE li=%lld t=%lld al=%lld c0=%lld c1=%lld y0=%lld y1=%lld r2=%lld okc=%lld d2raw=%lld lo=%lld na=%lld\\n",
                dbgv[t*64+32], dbgv[t*64+33], dbgv[t*64+34], dbgv[t*64+35], dbgv[t*64+36],
                dbgv[t*64+37], dbgv[t*64+38], dbgv[t*64+39], dbgv[t*64+40],
                dbgv[t*64+41], dbgv[t*64+42], dbgv[t*64+43]);
'''
t = t[:i] + new + t[j:]
# tiles 循环只留前 3 条，省屏幕
t = t.replace('for (int z = 0; z < (int)dbgv[t*64+40]; ++z) {', 'for (int z = 0; z < (int)dbgv[t*64+40] && z < 3; ++z) {')
io.open(TP, 'w', encoding='utf-8', newline='\n').write(t)
print('ok')
