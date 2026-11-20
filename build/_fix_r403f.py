# -*- coding: utf-8 -*-
"""r4_03 第 6 轮：只加一件事——把掩码本身的置位数数出来（前 64 lane / 前 2048 lane）。"""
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


rep("""    if (sinkf == -777.0f) { p1[0] = (int32_t)-1; }""",
    """    // ---- 掩码置位数：裁决 CompareScalar 到底压了多少 lane ----
    if (mode == 20u) {
        PipeBarrier<PIPE_ALL>();
        LocalTensor<uint32_t> m8w(TPosition::VECCALC, oM8, 2048u);
        int64_t tot = 0, fr = 0;
        for (int32_t w = 0; w < 64; ++w) {
            const uint32_t x = m8w.GetValue(w);
            int64_t c = 0;
            for (int32_t b = 0; b < 32; ++b) { if (((x >> b) & 1u) != 0u) { ++c; } }
            tot += c;
            if (w < 2) { fr += c; }
        }
        p0[2100] = tot;   // mask#0 在 2048 lane 上的置位数（期望 256）
        p0[2101] = fr;    // 其中前 64 lane（期望 8）
    }
    if (sinkf == -777.0f) { p1[0] = (int32_t)-1; }""", 'popcnt')

rep("""                printf("      pref[0..8] = %lld""",
    """                printf("      mask0 popcnt: 2048lane=%lld  64lane=%lld  (期望 256 / 8)\\n",
                       (long long)got0[2100], (long long)got0[2101]);
                printf("      pref[0..8] = %lld""", 'print')

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss)
bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('control:', bad, 'bytes:', len(s.encode('utf-8')))
