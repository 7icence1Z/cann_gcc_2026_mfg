# -*- coding: utf-8 -*-
import io
p = 'build/v2606_c5probe.py'
s = io.open(p, encoding='utf-8').read()
a = s.index("V6DECL = r'''")
b = s.index("'''", a + 16) + 3
new = r'''V6DECL = r"""
#include <cstdio>
// 40 个核线程共享一份计数器：**全部走 __atomic_fetch_add**（host 桩，慢无所谓，只求不丢数）。
//   ⚠️ 不用 thread_local：mingw-w64 的 emutls 在 40 线程 + 动态初始化下实测会读到垃圾
//      （同一份二进制两次运行给出 1e17 量级的假读数），故改全局 + 原子加。
static long long g_v6_stage = 0;
static long long g_v6_vops[64], g_v6_lanes[64], g_v6_vcyc[64];
static long long g_v6_get[64], g_v6_set[64], g_v6_gmget[64];
static long long g_v6_dma[64], g_v6_dmab[64], g_v6_msk[64], g_v6_cmp[64];
static long long g_v6_srt[64], g_v6_srtp[64];
static long long g_v6_c[96], g_v6_cn[96];
static inline void V6A(long long *p, long long v) { __atomic_fetch_add(p, v, __ATOMIC_RELAXED); }
static inline long long V6P(long long n) {
    const double cc = 0.036 * (double)n;
    const long long ci = (long long)cc;
    return ci > 73 ? ci : 73;
}
static inline int V6S() { return (int)__atomic_load_n(&g_v6_stage, __ATOMIC_RELAXED); }
static inline void V6Stage(int k) { __atomic_store_n(&g_v6_stage, (long long)(k & 63), __ATOMIC_RELAXED); }
static inline void V6V(long long n) {
    const int s = V6S(); V6A(&g_v6_vops[s], 1); V6A(&g_v6_lanes[s], n); V6A(&g_v6_vcyc[s], V6P(n));
}
static inline void V6Get()   { V6A(&g_v6_get[V6S()], 1); }
static inline void V6Set()   { V6A(&g_v6_set[V6S()], 1); }
static inline void V6GmGet() { V6A(&g_v6_gmget[V6S()], 1); }
static inline void V6Dma(long long b) { const int s = V6S(); V6A(&g_v6_dma[s], 1); V6A(&g_v6_dmab[s], b > 0 ? b : 0); }
static inline void V6Mask()  { V6A(&g_v6_msk[V6S()], 1); }
static inline void V6Cmp()   { V6A(&g_v6_cmp[V6S()], 1); }
static inline void V6Sort(long long p) { const int s = V6S(); V6A(&g_v6_srt[s], 1); V6A(&g_v6_srtp[s], p); }
static inline void V6Cnt(int id, long long v) { V6A(&g_v6_c[id], v); V6A(&g_v6_cn[id], 1); }
struct V6Dump {
    ~V6Dump() {
        for (int s = 0; s < 64; ++s) {
            if (g_v6_vops[s] || g_v6_dma[s] || g_v6_get[s] || g_v6_set[s] || g_v6_gmget[s] || g_v6_srt[s]) {
                fprintf(stderr, "V6 s=%d v=%lld l=%lld c=%lld g=%lld S=%lld G=%lld d=%lld b=%lld m=%lld p=%lld k=%lld q=%lld\n",
                        s, g_v6_vops[s], g_v6_lanes[s], g_v6_vcyc[s], g_v6_get[s], g_v6_set[s],
                        g_v6_gmget[s], g_v6_dma[s], g_v6_dmab[s], g_v6_msk[s], g_v6_cmp[s],
                        g_v6_srt[s], g_v6_srtp[s]);
            }
        }
        for (int i = 0; i < 96; ++i) {
            if (g_v6_cn[i]) { fprintf(stderr, "V6C i=%d v=%lld n=%lld\n", i, g_v6_c[i], g_v6_cn[i]); }
        }
    }
};
static V6Dump g_v6_dump;
"""'''
s = s[:a] + new + s[b:]
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched, len', len(s))
