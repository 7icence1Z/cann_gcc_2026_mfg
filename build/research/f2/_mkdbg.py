import io
p = r"build\research\f2\_dbg_radius.cpp"
s = io.open(p, encoding="utf-8", newline="").read()
s = s.replace('#include "kernel_operator.h"', '#include <cstdio>\n#include "kernel_operator.h"', 1)
anchor = """            PipeBarrier<PIPE_ALL>();                       // 3 段掩码写完 → 标量按位扫"""
ins = """            PipeBarrier<PIPE_ALL>();                       // 3 段掩码写完 → 标量按位扫
            if (q < 3) {
                fprintf(stderr, "DBG-q q=%lld qc=%lld lo=%lld hi=%lld | s=%lld,%lld,%lld l=%lld,%lld,%lld | w0=%08x,%08x,%08x w1=%08x,%08x,%08x w2=%08x,%08x,%08x\\n",
                        (long long)q, (long long)qc, (long long)lo, (long long)hi,
                        (long long)s0, (long long)s1, (long long)s2,
                        (long long)l0, (long long)l1, (long long)l2,
                        mkw.GetValue(wo0 + 0u), mkw.GetValue(wo1 + 0u), mkw.GetValue(wo2 + 0u),
                        mkw.GetValue(wo0 + 1u), mkw.GetValue(wo1 + 1u), mkw.GetValue(wo2 + 1u),
                        mkw.GetValue(wo0 + 2u), mkw.GetValue(wo1 + 2u), mkw.GetValue(wo2 + 2u));
            }"""
assert s.count(anchor) == 1
s = s.replace(anchor, ins, 1)
anchor2 = """                const int64_t jv = (int64_t)fm;
                ++moves;"""
ins2 = """                const int64_t jv = (int64_t)fm;
                if (q < 3) { fprintf(stderr, "DBG-m q=%lld cnt=%lld pick=%lld jv=%lld\\n",
                                     (long long)q, (long long)cntq, (long long)pick, (long long)jv); }
                ++moves;"""
assert s.count(anchor2) == 1
s = s.replace(anchor2, ins2, 1)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("dbg written")
