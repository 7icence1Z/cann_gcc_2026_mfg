# -*- coding: utf-8 -*-
"""生成 r4_03_packprobe.sh：从 r4_01 拷贝壳，只加两个 mode 裁决 GatherMask 的运行期 dst 偏移。
mode 20 = dst 用运行期元素偏移、且偏移 32 B 对齐（每个计数都是 256）
mode 21 = 同 mode 20，但 dst 整体 +1 个元素（4 B）⇒ 直接测"dst 是否必须 32 B 对齐"
"""
import io

SRC = r'build\devlab\research\c4\r4_01_costprobe.sh'
DST = r'build\devlab\research\c4\r4_03_packprobe.sh'

s = io.open(SRC, encoding='utf-8', newline='').read()
miss = []


def rep(old, new, tag):
    global s
    if old in s:
        s = s.replace(old, new, 1)
    else:
        miss.append(tag)


# ---------- 0. 头部注释 ----------
rep('#   mode 6..9 = 现状复刻，但 lane 砍到 512/256/128/64（8/4/2/1 repeat）  ← ⭐ L4/L5 判决实验',
    '#   mode 6..9 = 现状复刻，但 lane 砍到 512/256/128/64（8/4/2/1 repeat）  ← ⭐ L4/L5 判决实验\n'
    '#   mode 20   = ⭐ r4_03 唯一变量：GatherMask 的 dst 用**运行期元素偏移**（首尾相接），偏移 32 B 对齐\n'
    '#   mode 21   = 同 mode 20，但 dst 整体 +1 元素（4 B） ⇒ 裁决"dst 是否必须 32 B 对齐"\n'
    '#   mode20/21 的判定 = o0 前 2048 个 int64 必须逐位等于闭合式：slot s 在段 t=s//256 ⇒ 值 t + 8*(s-256t)',
    'hdr')

# ---------- 1. tiling 上界放开 ----------
rep('    if (d1 < 1 || d1 > 8) { return ge::GRAPH_FAILED; }',
    '    if (d1 < 1 || d1 > 64) { return ge::GRAPH_FAILED; }', 'tiling')

# ---------- 2. UB 分配 ----------
rep('    const uint32_t oQFL = cur; cur += 2048u;',
    '    const uint32_t oQFL = cur; cur += 2048u;\n'
    '    const uint32_t oM8  = cur; cur += 8u * 1024u;   // mode 20/21: 8 张带段掩码\n'
    '    const uint32_t oPK  = cur; cur += NB * 4u;      // mode 20/21: 压进同一缓冲（首尾相接）\n'
    '    const uint32_t oMD  = cur; cur += NB * 4u;      // mode 20/21: 每 lane 的 (i %% 8) 浮点表',
    'uballoc')

# ---------- 3. tensor 声明 ----------
rep('    LocalTensor<uint32_t> qfl(TPosition::VECCALC, oQFL, 512u);',
    '    LocalTensor<uint32_t> qfl(TPosition::VECCALC, oQFL, 512u);\n'
    '    LocalTensor<uint8_t>  m8 (TPosition::VECCALC, oM8, 8u * 1024u);\n'
    '    LocalTensor<int32_t>  pk (TPosition::VECCALC, oPK, NB);\n'
    '    LocalTensor<float>    md (TPosition::VECCALC, oMD, NB);',
    'tensordecl')

# ---------- 4. 模 8 表（每核一次，与 ixs/ixb 同位置） ----------
rep('        ixb.SetValue((int32_t)e, (int32_t)(e * 8u));',
    '        ixb.SetValue((int32_t)e, (int32_t)(e * 8u));\n'
    '        md.SetValue((int32_t)e, (float)(e % 8u));',
    'modtable')

# ---------- 5. mode 20/21 主体：插在平面加载之后、逐查询循环之前 ----------
anchor = """        Gather(c0, raw, ixu, 0u, nvu);
        Gather(c1, raw, ixu, 4u, nvu);
        PipeBarrier<PIPE_V>();
"""
body = anchor + """
        if (mode == 20u || mode == 21u) {
            // ---- r4_03 唯一变量：GatherMask 的 dst 用运行期元素偏移，8 段首尾相接 ----
            // 掩码 = (lane % 8 == t) ⇒ 每段计数恒为 256（nvu=2048 时），段起点 = 256*t（1024 B，32 B 对齐）
            // mode 21 把整块 dst 再 +1 元素（4 B）⇒ 故意制造 32 B 不对齐
            const uint32_t Q8 = 8u;
            uint32_t nq = (m < 64u) ? m : 64u;
            const int32_t  dsh = (mode == 21u) ? 1 : 0;
            for (uint32_t qb = 0u; qb + Q8 <= nq; qb += Q8) {
                uint32_t pref[9];
                pref[0] = 0u;
                for (uint32_t t8 = 0u; t8 < Q8; ++t8) {
                    LocalTensor<uint8_t> mq = m8[(int32_t)(t8 * 1024u)];
                    CompareScalar(mq, md, (float)t8, CMPMODE::EQ, al);
                    PipeBarrier<PIPE_V>();
                    uint32_t cnt = 0u;   // 标量累计（不读 UB 的 selv），只用 dst 偏移定位
                    GatherMask(pk[(int32_t)(pref[t8] + (uint32_t)dsh)], ixs,
                               mq.ReinterpretCast<uint32_t>(), true, nvu,
                               GatherMaskParams{1, 1, 0, 0}, cnt);
                    PipeBarrier<PIPE_ALL>();
                    pref[t8 + 1] = pref[t8] + cnt;
                }
                if (nbase == 0 && qb == 0u) {
                    for (int32_t s = 0; s < 2048; ++s) {
                        p0[s] = (int64_t)pk.GetValue(s);
                    }
                    for (int32_t u = 0; u < 9; ++u) { p0[2048 + u] = (int64_t)pref[u]; }
                }
            }
            continue;
        }
"""
rep(anchor, body, 'mode20')

# ---------- 6. driver：mode 循环只跑 0 / 20 / 21 ----------
rep('        for (int mode = 0; mode <= 9; ++mode) {\n'
    '        if (mode >= 6 && ri > 1) { continue; }',
    '        const int MODES[3] = {0, 20, 21};\n'
    '        for (int mi = 0; mi < 3; ++mi) {\n'
    '        const int mode = MODES[mi];\n'
    '        if (mode >= 20 && ri > 0) { continue; }',
    'drvloop')

# ---------- 7. driver：mode 20/21 的判定（o0 前 2048 + 9 个前缀和） ----------
old_ver = """            const char* ver = "-";
            if (mode == 0 || mode == 3 || mode == 5) {"""
new_ver = """            const char* ver = "-";
            if (mode == 20 || mode == 21) {
                CK(aclrtMemcpy(got0.data(), (size_t)m * K * 8, do0, (size_t)m * K * 8, ACL_MEMCPY_DEVICE_TO_HOST));
                const int sh = (mode == 21) ? 1 : 0;
                long bad = 0;
                long firstbad = -1;
                for (long sl2 = 0; sl2 < 2048; ++sl2) {
                    const long t8 = sl2 / 256, off = sl2 - 256 * t8;
                    const long exp = t8 + 8 * off;
                    if (got0[(size_t)(sl2 + sh)] != exp) {
                        if (firstbad < 0) { firstbad = sl2; }
                        ++bad;
                    }
                }
                long bade = 0;
                for (long u = 0; u < 9; ++u) {
                    if (got0[(size_t)(2048 + u + sh)] != 256 * u) { ++bade; }
                }
                printf("%-5d %-5s %-6d %10s %10s  %s  bad=%ld/%ld first@%ld got=%lld exp=%lld cntbad=%ld\\n",
                       ri, "-", mode, "-", "-", (bad == 0 && bade == 0) ? "PACK_OK" : "PACK_MISMATCH",
                       bad, 2048L, firstbad,
                       (firstbad < 0) ? 0LL : (long long)got0[(size_t)(firstbad + sh)],
                       (firstbad < 0) ? 0LL : (long long)((firstbad / 256) + 8 * (firstbad % 256)),
                       bade);
                ver = (bad == 0 && bade == 0) ? "PACK_OK" : "PACK_MISMATCH";
            }
            if (mode == 0 || mode == 3 || mode == 5) {"""
rep(old_ver, new_ver, 'drvver')

io.open(DST, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss)
bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('control:', bad, 'bytes:', len(s.encode('utf-8')))
