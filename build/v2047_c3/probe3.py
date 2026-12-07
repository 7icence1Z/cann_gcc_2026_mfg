# -*- coding: utf-8 -*-
"""探针 v3：记录 core0 tile1/t=0 前 6 个候选的 (li, d2 原始字, okc)。"""
import io

KP = 'ops/radius/v2047-c3-fp16/op_kernel/radius.cpp'
k = io.open(KP, encoding='utf-8', newline='').read()

A = '''                            if (okc) {
                                RadiusPut2(sk, a, qrow + cntq, qi, nbase + (int64_t)li, a0, b0, a1, b1);'''
B = '''#ifdef C3DBG42
                            if (a.bid == 0 && g_c3dbg[48] == 0 && t == 0 && r < 6) {
                                g_c3dbg[12 + r * 4 + 0] = (long long)li;
                                g_c3dbg[12 + r * 4 + 1] = (long long)(uint32_t)d2i.GetValue((uint32_t)(li >> 1u));
                                g_c3dbg[12 + r * 4 + 2] = okc ? 1 : 0;
                                if (r == 5) { g_c3dbg[48] = 1; }
                            }
#endif
                            if (okc) {
                                RadiusPut2(sk, a, qrow + cntq, qi, nbase + (int64_t)li, a0, b0, a1, b1);'''
assert k.count(A) == 1
k = k.replace(A, B)
io.open(KP, 'w', encoding='utf-8', newline='\n').write(k)

TP = 'build/v2047_c3/test_c3_fp16.py'
t = io.open(TP, encoding='utf-8', newline='').read()
A2 = '''            break;
        }
    }
#endif'''
B2 = '''            for (int z = 0; z < 6; ++z) {
                std::printf("  cand%d li=%lld d2raw=%lld okc=%lld\\n", z,
                    dbgv[t*64+12+z*4+0], dbgv[t*64+12+z*4+1], dbgv[t*64+12+z*4+2]);
            }
            break;
        }
    }
#endif'''
assert t.count(A2) == 1, t.count(A2)
t = t.replace(A2, B2)
io.open(TP, 'w', encoding='utf-8', newline='\n').write(t)
print('ok; CRLF =', io.open(TP, 'rb').read().count(b'\r\n'))
