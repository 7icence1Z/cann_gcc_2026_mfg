# -*- coding: utf-8 -*-
"""把 C3DBG42 探针接到 B 列（vec=True）并打印。"""
import io

P = 'build/v2047_c3/test_c3_fp16.py'
t = io.open(P, encoding='utf-8', newline='').read()

A1 = """        '#define RADIUS_PROBE 1' if vec else '',"""
B1 = """        '#define RADIUS_PROBE 1' if vec else '',
        '#define C3DBG42 1' if vec else '',"""

A2 = """    std::vector<long long> cmpv(40, 0), gmkv(40, 0);   // [v2047] 诊断：fp32 链的 CompareScalar / GatherMask 次数"""
B2 = """    std::vector<long long> cmpv(40, 0), gmkv(40, 0);   // [v2047] 诊断：fp32 链的 CompareScalar / GatherMask 次数
#ifdef C3DBG42
    std::vector<long long> dbgv(40 * 12, -1);
#endif"""

A3 = """                cmpv[t] = (long long)g_n_cmp;
                gmkv[t] = (long long)g_n_gmsk;"""
B3 = """                cmpv[t] = (long long)g_n_cmp;
                gmkv[t] = (long long)g_n_gmsk;
#ifdef C3DBG42
                for (int z = 0; z < 12; ++z) { dbgv[t * 12 + z] = g_c3dbg[z]; }   // 须在 thread_local 里拷
#endif"""

A4 = """        std::printf("FP32CHAIN cmp=%lld gmsk=%lld  (cmp>0 => RadiusTile4Scan \xe7\x9c\x9f\xe8\xb7\x91\xe4\xba\x86 fp32 \xe9\x93\xbe)\\n", sc, sg);
    }"""
# 用拆分拼接避免编码问题：直接定位到 printf 那一行的结尾
A4 = None

A5 = """    std::printf("H16CORE"""
B5 = """#ifdef C3DBG42
    for (int t = 0; t < 40; ++t) {
        if (dbgv[t * 12 + 11] == 1) {
            std::printf("C3DBG core=%d na=%lld al=%lld mcnt=%lld mcntH=%lld nh=%lld selv0=%lld selv1=%lld cntq0=%lld qq=%lld nvu=%lld t=%lld\\n",
                        t, dbgv[t*12+0], dbgv[t*12+1], dbgv[t*12+2], dbgv[t*12+3], dbgv[t*12+4],
                        dbgv[t*12+5], dbgv[t*12+6], dbgv[t*12+7], dbgv[t*12+8], dbgv[t*12+9], dbgv[t*12+10]);
            break;
        }
    }
#endif
    std::printf("H16CORE"""

for a, b in ((A1, B1), (A2, B2), (A3, B3), (A5, B5)):
    assert t.count(a) == 1, (t.count(a), a[:50])
    t = t.replace(a, b)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('wired; CRLF =', io.open(P, 'rb').read().count(b'\r\n'))
