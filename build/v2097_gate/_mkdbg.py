# -*- coding: utf-8 -*-
"""给 `_out/_tu_B.cpp` 造一份带自检的调试副本 `_out/_dbg_B.cpp`（只在本机排查用）。

补丁：
  1) `LocalTensor::GetValue/SetValue` 加 `g_vec_ub` 边界守卫（越界立刻打印返回地址并 `_Exit(9)`）；
  2) `RadiusCsrCntPut/Get` 加 `i` 越界与 `v` 离谱值诊断（这是本次 AV 的一号嫌疑）。
"""
import io

SRC = 'build/v2097_gate/_out/_tu_B.cpp'
DST = 'build/v2097_gate/_out/_dbg_B.cpp'

with io.open(SRC, encoding='utf-8', newline='') as f:
    t = f.read()

GUARD = r'''
static inline void _dbgChk(const void *p, size_t bytes, const char *what, int line) {
    const unsigned char *q = (const unsigned char *)p;
    if (q >= g_vec_ub && q + bytes <= g_vec_ub + sizeof(g_vec_ub)) { return; }
    std::fprintf(stderr, "UB-OOB %s line=%d off=%lld bytes=%zu ra=%p\n", what, line,
                 (long long)(q - g_vec_ub), bytes, __builtin_return_address(0));
    std::fflush(stderr);
    std::_Exit(9);
}
'''

k = t.index('template <typename T>\nstruct LocalTensor {')
t = t[:k] + GUARD + t[k:]

# 1) UB 边界守卫
old_gv = '    T GetValue(uint32_t i) const { ++g_n_get; return p[i]; }\n'
assert old_gv in t
t = t.replace(old_gv,
              '    T GetValue(uint32_t i) const { ++g_n_get; _dbgChk(p + i, sizeof(T), "GetValue", __LINE__); '
              'return p[i]; }\n', 1)
old_sv = '    void SetValue(uint32_t i, T v) { ++g_n_set; p[i] = v; }'
assert old_sv in t
t = t.replace(old_sv,
              '    void SetValue(uint32_t i, T v) { ++g_n_set; _dbgChk(p + i, sizeof(T), "SetValue", __LINE__); '
              'p[i] = v; }', 1)

# 2) cnt 存取诊断
old_put = ('    if (i < RadiusCsrUB<DD>::cnA) { u.cntA.SetValue((uint32_t)i, v); }\n'
           '    else { u.cntB.SetValue((uint32_t)(i - RadiusCsrUB<DD>::cnA), v); }')
assert old_put in t, 'cnt put anchor'
t = t.replace(old_put,
              '    if (i < 0 || i >= RadiusCsrUB<DD>::cnA + RadiusCsrUB<DD>::cnB) {\n'
              '        std::fprintf(stderr, "CNT-PUT idx=%d v=%d\\n", i, v); std::fflush(stderr); std::_Exit(7);\n'
              '    }\n'
              '    if (v < -1 || v > 8192) {\n'
              '        std::fprintf(stderr, "CNT-PUT-val idx=%d v=%d\\n", i, v); std::fflush(stderr); std::_Exit(7);\n'
              '    }\n'
              + old_put, 1)

old_get = ('    if (i < RadiusCsrUB<DD>::cnA) { return u.cntA.GetValue((uint32_t)i); }\n'
           '    return u.cntB.GetValue((uint32_t)(i - RadiusCsrUB<DD>::cnA));')
assert old_get in t, 'cnt get anchor'
t = t.replace(old_get,
              '    if (i < 0 || i >= RadiusCsrUB<DD>::cnA + RadiusCsrUB<DD>::cnB) {\n'
              '        std::fprintf(stderr, "CNT-GET idx=%d\\n", i); std::fflush(stderr); std::_Exit(7);\n'
              '    }\n'
              '    { const int32_t _v = (i < RadiusCsrUB<DD>::cnA) ? u.cntA.GetValue((uint32_t)i)\n'
              '                                                  : u.cntB.GetValue((uint32_t)(i - RadiusCsrUB<DD>::cnA));\n'
              '      if (_v < -1 || _v > 8192) {\n'
              '          std::fprintf(stderr, "CNT-GET-val idx=%d v=%d\\n", i, _v); std::fflush(stderr); std::_Exit(7);\n'
              '      }\n'
              '      return _v; }', 1)

# 3) cnt 写入点带上上下文（qi / q0 / bid / m / qn / qLo）
anchor = ('template <int DD, bool FP16, class SyncFn>\n'
          '__aicore__ inline bool RadiusGlobalCSR(')
assert anchor in t, 'global csr anchor'
helper = r'''
template <int DD>
__aicore__ inline void RadiusCsrCntPutDbg(RadiusCsrUB<DD> &u, int64_t qi, int64_t q0, int32_t v,
                                          int64_t bid, int64_t m, int32_t qn, int32_t qLo) {
    const int32_t i = (int32_t)(qi - q0);
    if (i < 0 || i >= RadiusCsrUB<DD>::cnA + RadiusCsrUB<DD>::cnB) {
        std::fprintf(stderr, "PUTCTX qi=%d q0=%d i=%d v=%d bid=%d m=%d qn=%d qLo=%d\n",
                     (int32_t)qi, (int32_t)q0, i, v, (int32_t)bid, (int32_t)m, qn, qLo);
        std::fflush(stderr);
        std::_Exit(6);
    }
    RadiusCsrCntPut<DD>(u, i, v);
}
'''
t = t.replace(anchor, helper + anchor, 1)
n = t.count('RadiusCsrCntPut<DD>(u, (int32_t)(qi - q0), cnt)')
t = t.replace('RadiusCsrCntPut<DD>(u, (int32_t)(qi - q0), cnt)',
              'RadiusCsrCntPutDbg<DD>(u, qi, q0, cnt, a.bid, m, qn, qLo)')
n2 = t.count('RadiusCsrCntPut<DD>(u, (int32_t)(qi - q0), 0)')
t = t.replace('RadiusCsrCntPut<DD>(u, (int32_t)(qi - q0), 0)',
              'RadiusCsrCntPutDbg<DD>(u, qi, q0, 0, a.bid, m, qn, qLo)')

with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
print('dbg written', 'CRLF=', t.count('\r\n'), 'sites=', n, n2)
