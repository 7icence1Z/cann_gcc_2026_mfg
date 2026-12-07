
# -*- coding: utf-8 -*-
import os
ROOT = r'D:\cann_gcc_2026_mfg'
kf = os.path.join(ROOT,'ops','radius','v2114-c6-csr-true','op_kernel','radius.cpp')
NL = chr(10)
src = open(kf,'rb').read().decode('utf-8')
def rep(old, new, cnt, tag):
    global src
    got = src.count(old)
    if got != cnt:
        raise SystemExit('[%s] %d != %d' % (tag, got, cnt))
    src = src.replace(old, new)
    print('  %s ok' % tag)

rep('    const uint64_t stB = kW ? ((4ull * (uint64_t)rst * (uint64_t)m + 31ull) & ~31ull) : 0ull;',
    NL.join(['    uint64_t stB = kW ? ((4ull * (uint64_t)rst * (uint64_t)m + 31ull) & ~31ull) : 0ull;',
             '    bool kScal = false;        // [v2114] 无垫存区 => o1 行逐命中标量写（不受 32 B 规则约束）']),
    1, 'stB')

OLD_CAP = NL.join([
'        if ((DD == 2) && !kW) {',
'            const int32_t gsC[5] = {32, 24, 16, 12, 8};',
'            bool picked = false;',
'            for (int32_t ci = 0; ci < 5; ++ci) {',
'                const int32_t cp = (gsC[ci] * gsC[ci] + 7) & ~7;               // ∈ {1024,576,256,144,64}',
'                const uint64_t hB = 40ull * 8ull * 4ull + 2ull * 40ull * (uint64_t)cp * 4ull;',
'                //   平面字节数：fp16 档 = 2 张 half 面 + 1 张 fp32 面（**不是** npA*planeXY，',
'                //   后者会把 pSJ 也按 half 算，少算 2n B ⇒ 会选中装不下的档）⇒ 分开写。',
'                const uint64_t plA = f16s ? (2ull * pHB + pSE) : ((uint64_t)npA * pSE);',
'                const uint64_t a0 = (uint64_t)nqA * qStep + plA + (f16s ? 0ull : hB);',
'                const uint64_t a1 = f16s ? hB : 0ull;',
'                if ((a0 + 32ull <= gO) && (a1 + 32ull <= gO)) {',
'                    G = gsC[ci]; C = cp; hInO1 = f16s; picked = true; break;',
'                }',
'            }',
'            if (!picked) { return false; }                        // 判据与核号无关 ⇒ 40 核一致回退',
'        } else {',
'            const uint64_t hB = 40ull * 8ull * 4ull + 2ull * 40ull * (uint64_t)C * 4ull;',
'            const uint64_t a0 = hB + (uint64_t)nqA * qStep + (uint64_t)npA * pSE + stB;',
'            if (a0 + 32ull > gO) { return false; }                // 与父包同式（c5 / c6 走这一支）',
'        }',
])
NEW_CAP = NL.join([
'        if ((DD == 2) && (kk <= 64)) {',
'            //   [v2114] 三态搜索，顺序 = 先零代价（垫存区），再大网格，最后无垫存区：',
'            //     垫存区 stB（逐命中零代价，只对 kW 有意义） -> hInO1（H 组搬 o1）-> kScal（小 k 才现实）。',
'            //   ⚠️ 顺序一旦改成先试 hO1，c3/c4 的选中值就会变 => 与父包不再逐位同形。',
'            const int32_t gsC[5] = {32, 24, 16, 12, 8};',
'            bool picked = false;',
'            for (int32_t ci = 0; ci < 5 && !picked; ++ci) {',
'                const int32_t cp = (gsC[ci] * gsC[ci] + 7) & ~7;               // ∈ {1024,576,256,144,64}',
'                const uint64_t hB = 40ull * 8ull * 4ull + 2ull * 40ull * (uint64_t)cp * 4ull;',
'                const uint64_t plA = f16s ? (2ull * pHB + pSE) : ((uint64_t)npA * pSE);',
'                const int32_t hN = f16s ? 1 : 2;              // fp16 档必须 H 搬 o1（父包不变）',
'                for (int32_t hi = 0; hi < hN && !picked; ++hi) {',
'                    const bool hO1c = f16s ? true : (hi == 1);',
'                    const int32_t sN = kW ? 2 : 1;            // kW 才有垫存区 / 标量写两态',
'                    for (int32_t si = 0; si < sN && !picked; ++si) {',
'                        const bool stg = (si == 0);',
'                        const uint64_t stBc = (kW && stg)',
'                            ? ((4ull * (uint64_t)rst * (uint64_t)m + 31ull) & ~31ull) : 0ull;',
'                        const uint64_t a0 = (uint64_t)nqA * qStep + plA + (hO1c ? 0ull : hB) + stBc;',
'                        const uint64_t a1 = hO1c ? hB : 0ull;',
'                        if ((a0 + 32ull <= gO) && (a1 + 32ull <= gO)) {',
'                            G = gsC[ci]; C = cp; hInO1 = hO1c;',
'                            stB = stBc; kScal = (kW && !stg); picked = true;',
'                        }',
'                    }',
'                }',
'            }',
'            if (!picked) { return false; }                        // 判据与核号无关 ⇒ 40 核一致回退',
'        } else {',
'            const uint64_t hB = 40ull * 8ull * 4ull + 2ull * 40ull * (uint64_t)C * 4ull;',
'            const uint64_t a0 = hB + (uint64_t)nqA * qStep + (uint64_t)npA * pSE + stB;',
'            if (a0 + 32ull > gO) { return false; }                // 与父包同式（c5 / k > 64 走这一支）',
'        }',
])
rep(OLD_CAP, NEW_CAP, 1, 'CAP')

rep('    const uint64_t stOff = o; if (kW) { o += stB; }',
    '    const uint64_t stOff = o; if (kW && !kScal) { o += stB; }   // [v2114] kScal 不占垫存区',
    1, 'stOff')

rep(NL.join(['        const int64_t st = p0 + ((((int64_t)npt * (int64_t)b8) / 8LL) & ~(int64_t)15);',
             '        if (p1 - st < 16) { continue; }               // 尾段不足 16 点就跳过（绝不读 a.x 之外）']),
    NL.join(['        int64_t st = p0 + ((((int64_t)npt * (int64_t)b8) / 8LL) & ~(int64_t)15);',
             '        //   [v2114] n < 640 => npt < 16 时父包「尾段不足 16 点就跳过」会让 8 段全跳 => bbox 恒 ±INF',
             '        //   => 阶段 2 判 bad => 40 核一致回退 => c6 在 n in [256,640) 永远进不来。改成取全局尾部 16 点；',
             '        //   n >= 640 的形状上行为与父包逐位相同（那些核本来就不会被跳过）。',
             '        if (p1 - st < 16) { st = (n >= (int64_t)16) ? (n - (int64_t)16) : (int64_t)0; }',
             '        if (st + 16 > n || st < 0) { continue; }      // 仅 n < 16 的退化形状（判题不存在）仍跳过']),
    1, 'bbox')

rep(NL.join(['        const int32_t nwp = (rst == 24) ? 3 : 1;     // 32 位字内的整周期数（rst ∈ {16,24,32}）',
             '        int32_t pat[3]; pat[0] = 0; pat[1] = 0; pat[2] = 0;']),
    NL.join(['        //   [v2114] 周期数 = rst / gcd(rst, 32)；rst ∈ {16,24,32} 时与父包同值，rst ∈ {40,48,56,64} => 5/3/7/2',
             '        int32_t nwp = 1;',
             '        {',
             '            int32_t ga = rst, gb = 32;',
             '            while (gb != 0) { const int32_t gt = ga % gb; ga = gb; gb = gt; }',
             '            nwp = rst / (ga > 0 ? ga : 1);',
             '        }',
             '        int32_t pat[8]; pat[0] = 0; pat[1] = 0; pat[2] = 0; pat[3] = 0;',
             '        pat[4] = 0; pat[5] = 0; pat[6] = 0; pat[7] = 0;']),
    1, 'mask-period')
open(kf,'wb').write(src.encode('utf-8'))
print('P3 ok bytes=%d' % len(src.encode('utf-8')))
