# -*- coding: utf-8 -*-
import io
p = 'build/v2020_csr/test_csr40.py'
t = io.open(p, encoding='utf-8').read()
t = t.replace('v2013', 'v2020').replace("PKG = 'v2020-global-csr'", "PKG = 'v2020-csr-fast'")
t = t.replace("PKG = 'v2013-global-csr'", "PKG = 'v2020-csr-fast'")
t = t.replace("    const int same = std::atoi(argv[9]);",
              "    const int same = std::atoi(argv[9]);\n"
              "    const int hot = (argc > 10) ? std::atoi(argv[10]) : 0;   // [v2020] 1 = 造一个\"超挤格\"")
t = t.replace(
    "    for (int64_t i = 0; i < n; ++i) { for (int c = 0; c < dd; ++c) { fx[(size_t)(i * dd + c)] = NextF(-1.0f, 1.0f); } }",
    "    for (int64_t i = 0; i < n; ++i) {\n"
    "        const bool inHot = (hot != 0) && (i >= n / 2);\n"
    "        for (int c = 0; c < dd; ++c) {\n"
    "            fx[(size_t)(i * dd + c)] = inHot ? NextF(-0.012f, 0.012f) : NextF(-1.0f, 1.0f);\n"
    "        }\n"
    "    }")
t = t.replace(
    "        for (int c = 0; c < dd; ++c) {\n"
    "            fy[(size_t)(i * dd + c)] = same ? fx[(size_t)((i % n) * dd + c)] : NextF(-1.0f, 1.0f);\n"
    "        }",
    "        const bool qHot = (hot != 0) && (i % 4 == 0);\n"
    "        for (int c = 0; c < dd; ++c) {\n"
    "            fy[(size_t)(i * dd + c)] = qHot ? NextF(-0.012f, 0.012f)\n"
    "                                    : (same ? fx[(size_t)((i % n) * dd + c)] : NextF(-1.0f, 1.0f));\n"
    "        }")
t = t.replace('"usage: exe out.bin n m d k r fp16 ign same\\n"',
              '"usage: exe out.bin n m d k r fp16 ign same [hot]\\n"')

i = t.index('CASES = [')
j = t.index(']\n\n\ndef main', i) + 1
NEW = '''CASES = [
    #   name                    n       m     d  k    r     f16 ign same hot csr_hit
    ('c4like-sparse-d2',      4096,  1024,  2, 64,  0.06, 0,  0,  0,  0, 1),   # 判题 c4 密度档（h≈9 < k）
    ('c4like-sparse-d2-ign',  4096,  1024,  2, 64,  0.10, 0,  1,  1,  0, 1),   # ignore_same_index + 同集
    ('dense-d2-hgtk-ign',     4096,  1024,  2, 64,  0.40, 0,  1,  1,  0, 1),   # D=2 稠密 h≫k + ign + 同集
    ('dense-d2-k128',         4096,  1024,  2, 128, 0.40, 0,  0,  0,  0, 1),   # K=128 稠密（选择缓冲边界）
    ('c5like-sparse-d3-f16',  4096,  1024,  3, 64,  0.20, 1,  1,  1,  0, 1),   # 判题 c5 档（fp16 + D=3 + 同集）
    ('dense-d3-f16-hgtk',     4096,  1024,  3, 64,  0.40, 1,  0,  0,  0, 1),   # D=3 稠密 h≫k（fp16）
    ('sparse-d3-fp32-ign',    6144,  1536,  3, 64,  0.20, 0,  1,  0,  0, 1),   # D=3 fp32 + ign
    ('c5scale-d3-f16',       16000,  2048,  3, 64,  0.20, 1,  1,  1,  0, 1),   # c5 实规模（n=16k,m=2048,k=64）
    ('c5scale-d3-fp32-dens', 16000,  2048,  3, 64,  0.25, 0,  0,  1,  0, 1),   # c5 实规模 + 稠密
    ('dense-r050-d3-f16',     4096,  1024,  3, 64,  0.50, 1,  0,  0,  0, 1),   # v2013 在此 poolBad 回退；v2020 必须真跑 CSR
    ('overfull-cell-hot-d2',  20000,  1024, 2, 64,  0.06, 0,  0,  0,  1, 1),   # ★单格 >4096 点：逐格标量兜底仍 40/40 进 CSR
    ('overfull-cell-hot-d3',  20000,  1024, 3, 64,  0.20, 1,  1,  0,  1, 1),   # ★D=3 fp16 超挤格
    ('r0-allminus',           4096,  1024,  2, 64,  0.00, 0,  0,  0,  0, 0),   # r=0 ⇒ 全 (-1,-1)，入场门回退
    ('degenerate-bigr',       4096,  1024,  2, 64,  8.00, 0,  0,  0,  0, 0),   # gn≤2 ⇒ 网格退化 ⇒ #1b 后一致回退
]'''
t = t[:i] + NEW + t[j:]
t = t.replace("""    for (name, n, m, d, k, r, f16, ign, same, hit) in CASES:
        args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
                '%d' % f16, '%d' % ign, '%d' % same, '0']""",
"""    for (name, n, m, d, k, r, f16, ign, same, hot, hit) in CASES:
        args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
                '%d' % f16, '%d' % ign, '%d' % same, '0', '%d' % hot]""")
t = t.replace("""        print('  %-22s  n=%-5d m=%-5d d=%d k=%-3d r=%-5.2f f16=%d ign=%d same=%d  A==B: %-5s '""",
"""        print('  %-24s  n=%-6d m=%-5d d=%d k=%-3d r=%-5.2f f16=%d ign=%d same=%d hot=%d  A==B: %-5s '""")
t = t.replace("""               % (name, n, m, d, k, r, f16, ign, same, str(eq), nok, nqsum, m, unw0, unw1,""",
"""               % (name, n, m, d, k, r, f16, ign, same, hot, str(eq), nok, nqsum, m, unw0, unw1,""")
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('patched', len(t))
