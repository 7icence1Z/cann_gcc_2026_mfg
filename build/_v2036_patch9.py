# -*- coding: utf-8 -*-
# [v2036 patch9] 修三件事（全部落在 `build/_v2036_arm.py`，它是新臂的唯一真源）：
#   ① CompareScalar 的 calCount 必须 **64 对齐**（血统包 L950 / L1197 同一律）
#      —— 原来逐桶传 clr（512 或桶尾余数，8 的倍数）⇒ 真机 ACL 507035 风险。
#      现在逐块传 cl64 = (cl+63)&~63，多出的 <= 63 lane 落在桶尾/填充槽/尾部哨兵，
#      标量侧按 `hi` 截断 ⇒ 绝不把下一桶的真点算进来。
#   ② nb 上限 64 → 32（建表 O(nb·n) 是本臂最大成本项）；CP 上界随之 8416 + 64 尾哨兵。
#   ③ 三桶合并成**一段连续扫**：一次 [bOff[bLo], bOff[bHi+1]) 长向量（块 512 → 2048）
#      + **每查询只 1 次 PIPE_ALL**（原来每桶 1 次），桶界用 bOff 差在标量侧切回来。
import io
import sys

P = 'build/_v2036_arm.py'
s = io.open(P, encoding='utf-8').read()
orig = s

REPS = []

# ---- ① 头注释：drain 与 UB 布局的说法 ----
REPS.append((
    '//   \u26a0\ufe0f \u6784\u5efa\u671f\u6bcf\u4e2a\u6876\u8981\u8bfb\u4e00\u6b21 `GatherMask` \u7684 selectCnt \u21d2 **\u6bcf\u6876\u4e00\u6b21 V\u2192S drain**\uff08\u672c\u5305\u6700\u5927\u672a\u77e5\u91cf\uff0c\n'
    '//   \u89c1 NOTES.md \u00a76 \u7684\u98ce\u9669\u767b\u8bb0\uff1bv2001 \u540c\u6784\uff09\u3002\n'
    '//\n'
    '//   UB \u5e03\u5c40\uff08\u6700\u574f `alN = 8192` / `nb = 61` \u21d2 `CP = 8624`\uff09\uff1a`uEnd = 180 864 B < 188 KB`\u3002\n',
    '//   \u26a0\ufe0f \u6784\u5efa\u671f\u6bcf\u4e2a\u6876\u8981\u8bfb\u4e00\u6b21 `GatherMask` \u7684 selectCnt \u21d2 **\u6bcf\u6876\u4e00\u6b21 V\u2192S drain**\uff08`nb <= 32`\n'
    '//   \u21d2 \u5efa\u8868\u6700\u574f 64 \u9053\u800c\u975e 122 \u9053\uff1b\u67e5\u8be2\u671f\u5df2\u5408\u5e76\u6210**\u6bcf\u67e5\u8be2 1 \u9053**\uff0c\u89c1 NOTES.md \u00a76\uff09\u3002\n'
    '//\n'
    '//   \u26a0\ufe0f `CompareScalar` \u7684 `calCount` \u5fc5\u987b **64 \u5bf9\u9f50**\uff08\u8840\u7edf\u5305 L950 / L1197 \u540c\u4e00\u5f8b\uff09\uff1b\u67e5\u8be2\u671f\u6309\n'
    '//   `cl64 = (cl + 63) & ~63` \u53d1\uff0c\u591a\u51fa\u7684 <= 63 lane \u843d\u5728\u6876\u5c3e / \u586b\u5145\u69fd / \u5c3e\u90e8\u54e8\u5175\u4e0a\uff0c\n'
    '//   \u6807\u91cf\u4fa7\u6309 `hi` \u622a\u65ad \u21d2 \u4e0d\u53c2\u4e0e\u4efb\u4f55\u6876\u7684\u547d\u4e2d\u96c6\u3002\n'
    '//\n'
    '//   UB \u5e03\u5c40\uff08\u6700\u574f `alN = 8192` / `nb = 32` \u21d2 `CP = 8416`\uff0c\u67e5\u8be2\u671f\u591a\u8bfb 64 \u4e2a float \u54e8\u5175\n'
    '//   \u21d2 `CP + 64 = 8480 <= 8640`\uff09\uff1a`uEnd = 180 864 B < 188 KB`\u3002\n'))

# ---- ② UB 偏移表注释 ----
REPS.append((
    '    // ---- UB \u504f\u79fb\u8868\uff08\u5168\u90e8 32 B \u5bf9\u9f50\uff1b\u6700\u574f nb = 61 \u21d2 CP = 8624\uff09----',
    '    // ---- UB \u504f\u79fb\u8868\uff08\u5168\u90e8 32 B \u5bf9\u9f50\uff1b\u6700\u574f nb = 32 \u21d2 CP = 8416 + 64 \u5c3e\u54e8\u5175 = 8480\uff09----'))

# ---- ③ 查询分块常量 ----
REPS.append((
    '    constexpr int32_t CH  = 4096;   // \u70b9 DMA \u5206\u5757\u70b9\u6570\n',
    '    constexpr int32_t CH  = 4096;   // \u70b9 DMA \u5206\u5757\u70b9\u6570\n'
    '    constexpr int32_t CHQ = 2048;   // \u67e5\u8be2\u671f\u5411\u91cf\u5206\u5757\u70b9\u6570\uff08d2/tt \u5404 4096\uff1bcl64 <= CHQ\uff09\n'))

# ---- ④ nb 上限 64 → 32 ----
REPS.append((
    '    //   nb = clamp(ceil(span/cw), 1, 64)\uff1a\u4e8c\u5206 6 \u6b65\u5728\u6d6e\u70b9\u57df\u53d6 ceil\uff08\u4e0d\u505a float\u2192int \u5f3a\u8f6c\uff09\u3002\n'
    '    int32_t nb = 64;\n'
    '    {\n'
    '        const float qq = span * invCW;\n'
    '        int32_t lo2 = 1;\n'
    '        int32_t hi2 = 64;\n',
    '    //   nb = clamp(ceil(span/cw), 1, 32)\uff1a\u4e8c\u5206 5 \u6b65\u5728\u6d6e\u70b9\u57df\u53d6 ceil\uff08\u4e0d\u505a float\u2192int \u5f3a\u8f6c\uff09\u3002\n'
    '    //   \u4e0a\u9650 32\uff08\u800c\u975e 64\uff09\uff1a\u5efa\u8868\u662f O(nb\u00b7n) \u7684 2 \u904d `CompareScalar(alN)` + `GatherMask(alN)`\uff0c\n'
    '    //   \u800c\u67e5\u8be2\u671f\u53ea\u626b 3/nb \u7684\u70b9 \u21d2 nb \u7ffb\u500d\u53ea\u628a\u5efa\u8868\u7ffb\u500d\u3001\u67e5\u8be2\u53ea\u5c11\u4e00\u534a\u3002\n'
    '    int32_t nb = 32;\n'
    '    {\n'
    '        const float qq = span * invCW;\n'
    '        int32_t lo2 = 1;\n'
    '        int32_t hi2 = 32;\n'))
REPS.append(('    if (nb > 64) { nb = 64; }\n', '    if (nb > 32) { nb = 32; }\n'))

# ---- ⑤ CP：多留 64 个 float 尾哨兵 ----
REPS.append((
    '    //   \u6876\u5bb9\u91cf CP = alN + 7\u00b7nb\uff08\u6bcf\u6876\u8865\u9f50 <= 7\uff09\uff1anl = 8192 / nb = 61 \u65f6 = 8624 <= 8640\u3002\n'
    '    int32_t CP = (int32_t)alN + 7 * nb;\n'
    '    CP = (CP + 7) & ~7;\n'
    '    if (CP > 8640) { return false; }\n',
    '    //   \u6876\u5bb9\u91cf CP = alN + 7\u00b7nb\uff08\u6bcf\u6876\u8865\u9f50 <= 7\uff09\uff1anb <= 32 \u21d2 CP <= 8192 + 224 = 8416\u3002\n'
    '    //   \u67e5\u8be2\u671f\u6309 64 \u5bf9\u9f50\u591a\u8bfb <= 63 lane \u21d2 \u672b\u6876\u53ef\u8bfb\u5230 CP + 63\uff1a\u5c3e\u90e8\u5fc5\u987b\u591a\u7559 64 \u4e2a float\u3002\n'
    '    int32_t CP = (int32_t)alN + 7 * nb;\n'
    '    CP = (CP + 7) & ~7;\n'
    '    if (CP + 64 > 8640) { return false; }\n'))

# ---- ⑥ bOff 数组随 nb 上限收窄 ----
REPS.append(('    int32_t bOff[65];\n', '    int32_t bOff[34];\n'))

# ---- ⑦ 查询内层：三桶合并成一段连续扫 + 每查询 1 次 PIPE_ALL + calCount 64 对齐 ----
A = '            for (int32_t s = 0; s < 3; ++s) { cnt3[s] = 0; }\n'
B = '            //   ---- \u4e09\u8def\u5f52\u5e76'
NEW = '''            for (int32_t s = 0; s < 3; ++s) { cnt3[s] = 0; }
            //   ===== \u4e09\u6876\u5408\u5e76\u6210\u4e00\u6bb5**\u8fde\u7eed\u626b**\uff1a\u6876 b \u7684\u70b9\u5728 sxA/sxB/sid \u91cc\u7269\u7406\u8fde\u7eed
            //   \u21d2 \u4e00\u6b21 [bOff[bLo], bOff[bHi+1]) \u957f\u5411\u91cf\u7b97\u5b8c\u8ddd\u79bb\u4e0e\u63a9\u7801\uff0c**\u6bcf\u67e5\u8be2\u53ea 1 \u6b21 V\u2192S**\uff08\u539f\u6765\u6bcf\u6876 1 \u6b21\uff09\u3002
            //   \u6876\u754c\u7528 `bOff` \u5dee\u5728\u6807\u91cf\u4fa7\u5207\u56de\u6765 \u21d2 \u6876\u95f4 0~7 \u4e2a\u586b\u5145\u69fd\u4e0e\u4e0b\u4e00\u6876\u7684\u771f\u5b9e\u70b9
            //   \u90fd\u4e0d\u4f1a\u88ab\u7b97\u8fdb\u4efb\u4f55\u6876\uff08\u5e76\u975e\u9760"\u5c3e\u90e8\u6070\u597d\u662f\u6bd2\u503c"\uff09\u3002
            const int32_t sB  = bOff[bLo];
            const int32_t tot = bOff[bHi + 1] - sB;
            const int32_t ns  = bHi - bLo;              // 0 / 1 / 2
            const int32_t nwB = ns + 1;
            int32_t off = 0;
            while (off < tot) {
                int32_t cl = tot - off;
                if (cl > CHQ) { cl = CHQ; }
                //   `CompareScalar` \u7684 `calCount` \u5fc5\u987b 64 \u5bf9\u9f50\uff08\u8840\u7edf\u5305 L950 / L1197 \u540c\u4e00\u5f8b\uff09\u3002
                //   \u591a\u51fa\u7684 <= 63 lane \u843d\u5728\u6876\u5c3e / \u586b\u5145\u69fd / \u5c3e\u90e8\u54e8\u5175\u4e0a\uff1b\u4e0b\u9762\u6309 `hi` \u622a\u65ad \u21d2 \u4e0d\u53c2\u4e0e\u3002
                const int32_t cl64 = (cl + 63) & ~63;
                const uint32_t clu = (uint32_t)cl64;
                //   ===== \u4e0e `RadiusUbDirect` **\u9010\u4f4d\u540c\u6784**\u7684\u7b97\u672f\u94fe\uff08\u540c\u7b97\u5b50\u3001\u540c\u987a\u5e8f\u3001\u540c float \u503c\uff09=====
                Adds(d2, sxAf[(uint32_t)(sB + off)], -yy0, clu);
                PipeBarrier<PIPE_V>();
                Mul(d2, d2, d2, clu);
                PipeBarrier<PIPE_V>();
                Adds(tt, sxBf[(uint32_t)(sB + off)], -yy1, clu);
                PipeBarrier<PIPE_V>();
                Mul(tt, tt, tt, clu);
                PipeBarrier<PIPE_V>();
                Add(d2, d2, tt, clu);
                PipeBarrier<PIPE_V>();
                //   \u6574\u5757\u4e00\u5f20\u63a9\u7801\u843d mk[0]\uff08<= CHQ \u4f4d = 256 B <= 1152 B\uff09\uff0c\u4e0d\u518d 512 \u4f4d\u4e00\u6bb5\u62fc\u63a5\u3002
                CompareScalar(mk, d2, a.r2, CMPMODE::LE, clu);
                PipeBarrier<PIPE_V>();
                PipeBarrier<PIPE_ALL>();             // V\u2192S\uff1a\u4e0b\u9762\u6309\u5b57\u8bfb\u63a9\u7801\u4f4d\uff08\u6bcf\u67e5\u8be2 1 \u9053\uff09
                for (int32_t s = 0; s < nwB; ++s) {
                    if (cnt3[s] >= kk32) { continue; }         // \u672c\u6876\u5df2\u591f kk \u4e2a
                    int32_t lo = bOff[bLo + s] - sB - off;
                    int32_t hi = bOff[bLo + s + 1] - sB - off;
                    if (lo < 0) { lo = 0; }
                    if (hi > cl) { hi = cl; }
                    if (lo >= hi) { continue; }                // \u672c\u5757\u4e0e\u672c\u6876\u4e0d\u76f8\u4ea4
                    //   \u4f4d\u626b\u63cf\uff1a\u63a9\u7801 LSB-first\uff08v653 \u5224\u9898\u8bc1\u5b9e\uff09\uff1b\u6876\u5185 `j` \u4e25\u683c\u5347\u5e8f\u3001\u5757\u5e8f\u4ea6\u5347\u5e8f
                    //   \u21d2 \u987a\u5e8f\u53d6\u524d kk \u4e2a\u5c31\u662f**\u672c\u6876\u7684 first-K**\uff08\u8de8\u6876\u518d\u4ea4\u7ed9\u4e09\u8def\u5f52\u5e76\uff09\uff1b
                    //   \u8de8\u5757\u65f6 `taken` \u7d2f\u8ba1\u4e0b\u53bb \u21d2 \u987a\u5e8f\u4e0d\u53d8\u3002
                    int32_t taken = cnt3[s];
                    const int32_t wh = (hi + 31) >> 5;
                    for (int32_t w = (lo >> 5); w < wh; ++w) {
                        const uint32_t mw = mkU.GetValue((uint32_t)w);
                        if (mw == 0u) { continue; }
                        for (int32_t p = 0; p < 32; ++p) {
                            if ((mw & (1u << (uint32_t)p)) == 0u) { continue; }
                            const int32_t pos = (w << 5) + p;
                            if (pos < lo) { continue; }
                            if (pos >= hi) { break; }
                            hj[s * 32 + taken] = sid.GetValue((uint32_t)(sB + off + pos));
                            ++taken;
                            if (taken >= kk32) { break; }
                        }
                        if (taken >= kk32) { break; }
                    }
                    cnt3[s] = taken;
                }
                off += cl;
            }
'''

assert s.count(A) == 1, ('A', s.count(A))
assert s.count(B) == 1, ('B', s.count(B))
i = s.index(A)
j = s.index(B)
assert i < j, (i, j)
s = s[:i] + NEW + s[j:]

for old, new in REPS:
    c = s.count(old)
    assert c == 1, ('REPS 命中 %d 次: %r' % (c, old[:70]))
    s = s.replace(old, new)

# 旧代码里不该再出现的形态
for bad in ('int32_t nb = 64', 'if (nb > 64)', 'bOff[65]', 'cl > 512', 'const int32_t lk  = bOff[b + 1] - sOf;'):
    assert bad not in s, bad

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('arm bytes %d -> %d' % (len(orig), len(s)))
print('CompareScalar count in arm:', s.count('CompareScalar('))
print('CHQ count:', s.count('CHQ'))
print('PIPE_ALL in arm:', s.count('PipeBarrier<PIPE_ALL>'))
print('RESULT(patch9): OK')
