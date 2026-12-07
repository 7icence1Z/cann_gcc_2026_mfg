# -*- coding: utf-8 -*-
# v1830-c6bin2：桶数 NB1 24 → 64（lead 2026-11-28 裁决：64 最优、16 太粗、256 建表压死）
#   + `nmem` 随 NB1 重算（lead 上一封信明确要求"三张 n 长数组加进来后必须重算 ubEnd"）
#   + `win` 探针（只活在 V1830_BIN_TRACE 里，release 编成 0）
import io

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = ROOT + r'\ops\radius\v1830-c6bin2\op_kernel\radius.cpp'

s = io.open(SRC, encoding='utf-8', newline='').read()

REPL = []

# 1) NB1 改成可用 -DV1830_NB1 覆盖的宏，默认 64
REPL.append((
    '    enum { NB1 = 24, QCH = 512, KMAX = 64 };',
    '#ifndef V1830_NB1\n'
    '#define V1830_NB1 64\n'
    '#endif\n'
    '    enum { NB1 = V1830_NB1, QCH = 512, KMAX = 64 };'))

# 2) nmem：毒区 + 桶间对齐缝（≤ 8·NB1 槽）+ 64 槽的 64 对齐读松弛
REPL.append((
    '    // 点平面 + 三张排序数组的总长：多留 384 槽（毒区 + 64 对齐读的松弛），再上取整到 64 的倍数\n'
    '    //   ⇒ `off + al2 ≤ last + 63 ≤ n + 255 < nmem` 成立（命题 3 的边界）。\n'
    '    const int64_t nmem = ((n + 384 + 63) / 64) * 64;',
    '    // 点平面 + 三张排序数组的总长：`n + 8·NB1`（桶间对齐缝上界，见闸 17）+ 64（64 对齐读的松弛），\n'
    '    //   再上取整到 64 的倍数 ⇒ `off + al2 ≤ last + 63 ≤ nmem` 成立（命题 3 的边界）。\n'
    '    //   ⚠️ 随 `NB1` 增长必须重算：NB1=24 ⇒ +256；NB1=64 ⇒ +576。\n'
    '    const int64_t nmem = ((n + 8 * (int64_t)NB1 + 64 + 63) / 64) * 64;'))

# 3) win 探针
REPL.append((
    'extern int g_ab_core;\n',
    'extern int g_ab_core;\n'
    'extern int g_win[8192];      // bn=40 每核前 64 条查询的窗口长度（元素数）\n'))

REPL.append((
    '            const int64_t last  = (int64_t)bas.GetValue((uint32_t)(bHi + 1));',
    '            const int64_t last  = (int64_t)bas.GetValue((uint32_t)(bHi + 1));\n'
    '#if V1830_BIN_TRACE\n'
    '            if (g_ab_core >= 0 && g_ab_core < 64 && (int32_t)q < 64) {\n'
    '                g_win[g_ab_core * 64 + (int32_t)q] = (int32_t)(last - first);\n'
    '            }\n'
    '#endif'))

for old, new in REPL:
    c = s.count(old)
    assert c == 1, 'anchor*%d: %r' % (c, old[:60])
    s = s.replace(old, new, 1)

assert s.count('NB1 = 24') == 0
io.open(SRC, 'w', encoding='utf-8', newline='\n').write(s)
print('NB1=64 + nmem 重算 + win 探针  已应用 (%d B)' % len(s))
