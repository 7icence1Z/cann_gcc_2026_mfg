# -*- coding: utf-8 -*-
"""r4_03 第 7 轮（定案发）：
  ① 原语覆盖律 —— 同一条 CompareScalar 用 calCount = 64/256/1024/2048，看掩码置位数怎么长；
  ② md 表完好性 —— 标量统计 2048 项之和、==0/==1/==7 的计数、抽样值。
"""
import io

p = r'build\devlab\research\c4\r4_03_packprobe.sh'
s = io.open(p, encoding='utf-8', newline='').read()
miss = []


def rep(old, new, tag):
    global s
    if old in s:
        s = s.replace(old, new, 1)
    else:
        miss.append(tag)


# ---- ① 覆盖律测试：借用 m8 的槽 4..7 ----
rep("""                    pref[t8 + 1] = pref[t8] + (uint32_t)cnt;
                }
            }
            continue;""",
    """                    pref[t8 + 1] = pref[t8] + (uint32_t)cnt;
                }
                // ---- 覆盖律：同一条 CompareScalar 只改 calCount，看掩码置位数如何增长 ----
                LocalTensor<uint8_t> mc(TPosition::VECCALC, oM8 + 4u * 1024u, 4096u);
                CompareScalar(mc, md, 0.0f, CMPMODE::EQ, 64u);
                CompareScalar(mc[1024], md, 0.0f, CMPMODE::EQ, 256u);
                CompareScalar(mc[2048], md, 0.0f, CMPMODE::EQ, 1024u);
                CompareScalar(mc[3072], md, 0.0f, CMPMODE::EQ, 2048u);
                PipeBarrier<PIPE_ALL>();
            }
            continue;""", 'coverage')

# ---- ② md 完好性 + 4 张掩码的置位数（放在空槽收尾之后）----
rep("""        p0[2100] = tot;   // mask#0 在 2048 lane 上的置位数（期望 256）
        p0[2101] = fr;    // 其中前 64 lane（期望 8）""",
    """        p0[2100] = tot;   // mask#0 在 2048 lane 上的置位数（期望 256）
        p0[2101] = fr;    // 其中前 64 lane（期望 8）
        // ---- 覆盖律四个 calCount 的置位数（期望 8 / 32 / 128 / 256）----
        for (int32_t k = 0; k < 4; ++k) {
            LocalTensor<uint32_t> mw(TPosition::VECCALC, oM8 + (4 + k) * 1024u, 64u);
            int64_t t2 = 0;
            for (int32_t w = 0; w < 64; ++w) {
                const uint32_t x = mw.GetValue(w);
                for (int32_t b = 0; b < 32; ++b) { if (((x >> b) & 1u) != 0u) { ++t2; } }
            }
            p0[2110 + k] = t2;
        }
        // ---- md 表完好性（纯标量读）----
        int64_t summd = 0, c0 = 0, c1 = 0, c7 = 0;
        for (int32_t e = 0; e < 2048; ++e) {
            const float v = md.GetValue(e);
            summd += (int64_t)v;
            if (v == 0.0f) { ++c0; }
            if (v == 1.0f) { ++c1; }
            if (v == 7.0f) { ++c7; }
        }
        p0[2120] = summd;          // 期望 7168 = 256*(0+1+..+7)
        p0[2121] = c0;             // 期望 256
        p0[2122] = c1;             // 期望 256
        p0[2123] = c7;             // 期望 256
        p0[2124] = (int64_t)md.GetValue(64);    // 期望 0
        p0[2125] = (int64_t)md.GetValue(1999);  // 期望 7""", 'mdchk')

# ---- ③ 驱动打印 ----
rep("""                printf("      mask0 popcnt: 2048lane=%lld  64lane=%lld  (期望 256 / 8)\\n",
                       (long long)got0[2100], (long long)got0[2101]);""",
    """                printf("      mask0 popcnt: 2048lane=%lld  64lane=%lld  (期望 256 / 8)\\n",
                       (long long)got0[2100], (long long)got0[2101]);
                printf("      覆盖律 calCount=64/256/1024/2048 -> %lld %lld %lld %lld  (期望 8 32 128 256)\\n",
                       (long long)got0[2110], (long long)got0[2111],
                       (long long)got0[2112], (long long)got0[2113]);
                printf("      md: sum=%lld c0=%lld c1=%lld c7=%lld  md[64]=%lld md[1999]=%lld  (期望 7168 256 256 256 0 7)\\n",
                       (long long)got0[2120], (long long)got0[2121], (long long)got0[2122],
                       (long long)got0[2123], (long long)got0[2124], (long long)got0[2125]);""", 'print')

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss)
bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('control:', bad, 'bytes:', len(s.encode('utf-8')))
