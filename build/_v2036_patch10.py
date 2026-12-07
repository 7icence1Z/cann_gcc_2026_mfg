# -*- coding: utf-8 -*-
# [v2036 patch10] 测试台跟着 kernel 改：
#   ③ 锚点从"每桶 lk"改成"每块 cl"（新内层是**合并连续扫**，扫描长度 = Σ 块长）
#   ④ 锚点从"每桶 cnt3[s] = taken"（现在每块都会执行 ⇒ 会重复累加）改成归并之前一次汇总
#   另加 3 个用例：k=32（必须 fail-closed）/ nb 被钳到 32 的边界 / nb≈8 ⇒ 强制 2 块（桶跨块）
import io

P = 'build/v2036_c6_ubxband/test_ubxband40.py'
s = io.open(P, encoding='utf-8').read()

OLD3 = """    # \u2462 \u6876\u5185\u626b\u63cf\u957f\u5ea6\uff08\u771f\u5b9e lane \u6570\uff09
    ('const int32_t lk  = bOff[b + 1] - sOf;',
     'const int32_t lk  = bOff[b + 1] - sOf;\\n'
     '                g_x_per[(int)a.bid][2] += (long long)lk;\\n'
     '                if (lk > g_x_len_max[(int)a.bid]) { g_x_len_max[(int)a.bid] = lk; }'),
    # \u2463 \u6bcf\u6876\u53d6\u51fa\u7684\u5019\u9009\u4e2a\u6570 / \u662f\u5426\u88ab k \u622a\u65ad
    ('cnt3[s] = taken;',
     'cnt3[s] = taken;\\n'
     '                g_x_per[(int)a.bid][3] += (long long)taken;\\n'
     '                g_x_per[(int)a.bid][4] += (taken >= kk32) ? 1 : 0;'),
"""
NEW3 = """    # \u2462 \u6bcf\u5757\u7684\u5411\u91cf\u626b\u63cf\u957f\u5ea6\uff08\u5408\u5e76\u8fde\u7eed\u626b\uff1a\u03a3 cl == tot\uff09
    ('if (cl > CHQ) { cl = CHQ; }',
     'if (cl > CHQ) { cl = CHQ; }\\n'
     '                g_x_per[(int)a.bid][2] += (long long)cl;\\n'
     '                if (cl > g_x_len_max[(int)a.bid]) { g_x_len_max[(int)a.bid] = cl; }'),
    # \u2463 \u6bcf\u67e5\u8be2\u53d6\u51fa\u7684\u5019\u9009\u4e2a\u6570 / \u88ab k \u622a\u65ad\u7684\u6876\u6570\uff08\u5728\u5f52\u5e76\u4e4b\u524d**\u4e00\u6b21**\u6c47\u603b\uff09
    ('            //   ---- \u4e09\u8def\u5f52\u5e76',
     '            { int32_t _sm = 0; const int32_t _nbs = bHi - bLo + 1;\\n'
     '              for (int32_t _s = 0; _s < 3; ++_s) { _sm += cnt3[_s]; }\\n'
     '              g_x_per[(int)a.bid][3] += (long long)_sm;\\n'
     '              for (int32_t _s = 0; _s < _nbs; ++_s) { g_x_per[(int)a.bid][4] += (cnt3[_s] >= kk32) ? 1 : 0; } }\\n'
     '            //   ---- \u4e09\u8def\u5f52\u5e76'),
"""
assert s.count(OLD3) == 1, s.count(OLD3)
s = s.replace(OLD3, NEW3)

# ---- 新用例 ----
OLD_CASES = """    ('j-wide-fallback',    4097, 2048, 2,  7, 100.0, 4, 9310, 'cloud'),
"""
assert s.count(OLD_CASES) == 1, s.count(OLD_CASES)
NEW_CASES = OLD_CASES + """    #   k % 8 == 0 \u6863 \u21d2 \u672c\u81c2\u5fc5\u987b fail-closed\uff08\u8d70 `Process()` \u5feb\u8def\uff09\uff0c\u9010\u69fd\u4ecd\u987b\u4e0e golden \u76f8\u540c
    ('k-k32-fallback',     8192, 2048, 2, 32, 1.2,  32, 9311, 'cloud'),
    #   nb \u88ab\u94b3\u5230\u4e0a\u9650 32\uff08r \u5c0f \u21d2 \u51e0\u4f55\u6876\u6570 61\uff09\uff1a\u6bcf\u6876 ~256 \u70b9
    ('l-nb32-clamp',       8192, 2048, 2,  9, 0.55, 32, 9312, 'cloud'),
    #   \u7a84\u6876 / \u591a\u5757\uff1anb \u2248 8 \u21d2 tot \u2248 3072 > CHQ(2048) \u21d2 \u5f3a\u5236 2 \u5757\uff08\u6709\u6876\u8de8\u5757\u8fb9\u754c\uff09
    ('m-2chunk-r39',       8192, 2048, 2, 31, 3.90, 32, 9313, 'cloud'),
"""
s = s.replace(OLD_CASES, NEW_CASES)

# ---- fail-closed 期望值：k- 也是 0 ----
OLD_W = "    want_enter = 0 if name.startswith(('h-', 'j-')) else 40\n"
assert s.count(OLD_W) == 1
s = s.replace(OLD_W, "    want_enter = 0 if name.startswith(('h-', 'j-', 'k-')) else 40\n")

# ---- 判据注释更新 ----
s = s.replace('#     [2] \u03a3 \u5b9e\u9645\u626b\u63cf lane\uff08\u4e09\u6876 lk \u4e4b\u548c\uff09\u21d2 avg_len = [2]/[1]\uff08\u526a\u679d\u7387 = 1 \u2212 avg_len/alN\uff09',
              '#     [2] \u03a3 \u5b9e\u9645\u626b\u63cf lane\uff08\u5408\u5e76\u8fde\u7eed\u626b\u7684 \u03a3 cl\uff09\u21d2 avg_len = [2]/[1]\uff08\u526a\u679d\u7387 = 1 \u2212 avg_len/alN\uff09')

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patch10 applied; CASES count check:')
for tok in ("k-k32-fallback", "l-nb32-clamp", "m-2chunk-r39", "if (cl > CHQ)", "_nbs = bHi - bLo + 1"):
    print(' ', tok, s.count(tok))
print('RESULT(patch10): OK')
