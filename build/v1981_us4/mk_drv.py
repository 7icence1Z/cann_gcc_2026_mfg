# -*- coding: utf-8 -*-
"""生成 `build/v1981_us4/drv1981.cpp`：以 `build/v1978_all8/drv1978.cpp` 为唯一血统（只读），
在**新文件**上做三处 v1981 专用改造（父包一个字节都不动）：

  ① **对齐**：入口闸 `fastOK` 要求 `x & 31 == 0` 与 `out & 63 == 0`，
     而父驱动直接喂 `std::vector<uint8_t>::data()` / `std::vector<int64_t>::data()`
     ⇒ 在 Windows 上**不保证** 32 B / 64 B 对齐，一旦不满足就整包落回 `Process()`，
     `RadiusSmallDirect` 一次都进不去（这就是 v1978 的入口测试看不到命中数的原因）。
     本驱动把 x/y 复制到 32 B 对齐的缓冲、把输出块起点抬到 256 B 对齐。
  ② **PROBE**（`-DV1981_PROBE`）：把内核探针数组（`g_probe_call/g_probe_hit`，由
     `test_v1981.py` 在**编译副本**里注入 ++ 语句）逐核打印出来 ⇒ 证明"20/20 核命中"。
  ③ usage 行带上 probe 说明。

其余逐字相同（用例文件格式、SENT 哨兵、canary、mode A/B、STAT 行）。

用法: python -B build/v1981_us4/mk_drv.py
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'build', 'v1978_all8', 'drv1978.cpp')
DST = os.path.join(HERE, 'drv1981.cpp')

with io.open(SRC, encoding='utf-8', newline='') as f:
    s = f.read()
assert '\r' not in s

R = []


def rep(a, b):
    global s
    assert s.count(a) == 1, (s.count(a), a[:60])
    s = s.replace(a, b)
    R.append(a[:48].replace('\n', '\\n'))


# ---- ① 对齐工具 + CaseIn 增加对齐副本字段 ----
rep('#include <vector>\n',
    '#include <vector>\n'
    '#include <cstdint>\n'
    '\n'
    '// [v1981] 把指针抬到 a 字节对齐（a 必须是 2 的幂）\n'
    'template <typename T>\n'
    'static T *v1981_align(T *p, uintptr_t a) {\n'
    '    return reinterpret_cast<T *>((reinterpret_cast<uintptr_t>(p) + (a - 1u)) & ~(a - 1u));\n'
    '}\n')

rep('    std::vector<int64_t> px, py;\n    std::vector<uint8_t> xbuf, ybuf;\n',
    '    std::vector<int64_t> px, py;\n'
    '    std::vector<uint8_t> xbuf, ybuf;\n'
    '    std::vector<uint8_t> xa, ya;          // [v1981] 32 B 对齐副本\n'
    '    uint8_t *xp = nullptr;                 // [v1981] 入口闸要求 x & 31 == 0\n'
    '    uint8_t *yp = nullptr;\n')

# ---- ① call_entry 用对齐指针 ----
rep('    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());\n'
    '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());\n',
    '    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xp);\n'
    '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.yp);\n')

# ---- ① 读完用例后做对齐副本 ----
rep('    const int64_t isz = c.fp16 ? 2 : 4;\n',
    '    c.xa.assign(c.xbuf.size() + 64u, 0u);\n'
    '    c.ya.assign(c.ybuf.size() + 64u, 0u);\n'
    '    c.xp = v1981_align(c.xa.data(), 32u);\n'
    '    c.yp = v1981_align(c.ya.data(), 32u);\n'
    '    if (!c.xbuf.empty()) { memcpy(c.xp, c.xbuf.data(), c.xbuf.size()); }\n'
    '    if (!c.ybuf.empty()) { memcpy(c.yp, c.ybuf.data(), c.ybuf.size()); }\n'
    '\n'
    '    const int64_t isz = c.fp16 ? 2 : 4;\n')

# ---- ① 输出块 256 B 对齐 ----
rep('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);\n'
    '    __gm__ int64_t *base = big.data() + PAD + off8 / 8;\n',
    '    std::vector<int64_t> bigv((size_t)(2 * E + 2 * PAD + 8 + 64), 424242);\n'
    '    int64_t *big = v1981_align(bigv.data(), 256u);   // [v1981] out & 63 == 0（入口闸）\n'
    '    __gm__ int64_t *base = big + PAD + off8 / 8;\n')

# ---- ② PROBE 打印（只在 -DV1981_PROBE 时编进来）----
rep('    FILE *o = fopen(argv[2], "wb");\n',
    '#ifdef V1981_PROBE\n'
    '    {\n'
    '        int call = 0, hit = 0, hitCores = 0;\n'
    '        for (int i = 0; i < 64; ++i) { call += g_probe_call[i]; hit += g_probe_hit[i]; }\n'
    '        for (int64_t b2 = 0; b2 < bn && b2 < 64; ++b2) {\n'
    '            if (g_probe_hit[(int)b2] > 0) { ++hitCores; }\n'
    '        }\n'
    '        fprintf(stderr, "PROBE call=%d hit=%d hitCores=%d bn=%lld\\n",\n'
    '                call, hit, hitCores, (long long)bn);\n'
    '        for (int64_t b2 = 0; b2 < bn && b2 < 64; ++b2) {\n'
    '            fprintf(stderr, "PROBE bid=%lld call=%d hit=%d\\n",\n'
    '                    (long long)b2, g_probe_call[(int)b2], g_probe_hit[(int)b2]);\n'
    '        }\n'
    '    }\n'
    '#endif\n'
    '    FILE *o = fopen(argv[2], "wb");\n')

# ---- ③ usage ----
rep('"usage: %s <case.txt> <out.txt> <bn> <small 0|1> <A|B> [off8]\\n"',
    '"usage: %s <case.txt> <out.txt> <bn> <small 0|1> <A|B> [off8]   [-DV1981_PROBE 时打印 PROBE 行]\\n"')

with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
    f.write(s)
print('写出 %s  %d B（%d 处改造）' % (DST, len(s.encode('utf-8')), len(R)))
for r in R:
    print('  · ' + r)
