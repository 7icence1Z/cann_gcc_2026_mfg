import io
src = r"ops\radius\v504-f2count\op_kernel\radius.cpp"
dst = r"build\research\f2\_dbgc.cpp"
s = io.open(src, encoding="utf-8", newline="").read()
s = s.replace('#include "kernel_operator.h"', '#include <cstdio>\n#include "kernel_operator.h"', 1)
a = """            RadiusPut(a.o0, a.o1, i * kk + 1, (int64_t)tr.GetValue((uint32_t)(4 * q + 1)),
                      (int64_t)tr.GetValue((uint32_t)(4 * q + 3)), a0, b0, a1, b1);"""
b = a + """
            fprintf(stderr, "DBGPROBE q=%lld i=%lld kk=%lld a0=%lld b0=%lld tr=%lld,%lld,%lld,%lld\\n",
                    (long long)q, (long long)i, (long long)kk, (long long)a0, (long long)b0,
                    (long long)tr.GetValue((uint32_t)(4 * q + 0)), (long long)tr.GetValue((uint32_t)(4 * q + 1)),
                    (long long)tr.GetValue((uint32_t)(4 * q + 2)), (long long)tr.GetValue((uint32_t)(4 * q + 3)));"""
assert s.count(a) == 1
s = s.replace(a, b, 1)
io.open(dst, "w", encoding="utf-8", newline="").write(s)
print("dbgc ok")
