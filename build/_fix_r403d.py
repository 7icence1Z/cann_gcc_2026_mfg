# -*- coding: utf-8 -*-
"""r4_03 第 4 轮：不再判闭合式，改为打 12 个原始槽 + 去重计数 + 位置反查，用来看清布局。"""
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


old = s[s.index('            if (mode == 20 || mode == 22) {'):]
old = old[:old.index('\n            }\n') + len('\n            }\n')]

new = """            if (mode == 20 || mode == 22) {
                CK(aclrtMemcpy(got0.data(), (size_t)m * K * 8, do0, (size_t)m * K * 8, ACL_MEMCPY_DEVICE_TO_HOST));
                const int bs = (mode == 22) ? 2100 : 0;
                const long SL[12] = {0, 1, 2, 7, 8, 9, 15, 16, 31, 32, 255, 256};
                std::vector<int64_t> raw;
                for (int t = 0; t < 12; ++t) { raw.push_back(got0[(size_t)(bs + SL[t])]); }
                // 去重 + 位置反查：值 v 应在槽 256*(v%8) + v/8
                std::vector<char> seen(4096, 0);
                long distinct = 0, inrange = 0, posok = 0;
                for (long sl2 = 0; sl2 < 2048; ++sl2) {
                    const int64_t v = got0[(size_t)(bs + sl2)];
                    if (v >= 0 && v < 4096 && !seen[(size_t)v]) { seen[(size_t)v] = 1; ++distinct; }
                    if (v >= 0 && v < 2048) {
                        ++inrange;
                        if ((256 * (v % 8) + v / 8) == sl2) { ++posok; }
                    }
                }
                long posof[4] = {-1, -1, -1, -1};
                for (long sl2 = 0; sl2 < 2048; ++sl2) {
                    const int64_t v = got0[(size_t)(bs + sl2)];
                    if (v >= 0 && v < 4) { posof[v] = sl2; }
                }
                printf("%-5d %-5s %-6d %10s %10s  LAYOUT  distinct=%ld inrange=%ld posok=%ld p0=%ld p1=%ld p2=%ld p3=%ld\\n",
                       ri, "-", mode, "-", "-", distinct, inrange, posok, posof[0], posof[1], posof[2], posof[3]);
                printf("      raw[s=0,1,2,7,8,9,15,16,31,32,255,256] = %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld %lld\\n",
                       (long long)raw[0], (long long)raw[1], (long long)raw[2], (long long)raw[3],
                       (long long)raw[4], (long long)raw[5], (long long)raw[6], (long long)raw[7],
                       (long long)raw[8], (long long)raw[9], (long long)raw[10], (long long)raw[11]);
                printf("      pref[0..8] = %lld %lld %lld %lld %lld %lld %lld %lld %lld\\n",
                       (long long)got0[(size_t)(bs + 2048)], (long long)got0[(size_t)(bs + 2049)],
                       (long long)got0[(size_t)(bs + 2050)], (long long)got0[(size_t)(bs + 2051)],
                       (long long)got0[(size_t)(bs + 2052)], (long long)got0[(size_t)(bs + 2053)],
                       (long long)got0[(size_t)(bs + 2054)], (long long)got0[(size_t)(bs + 2055)],
                       (long long)got0[(size_t)(bs + 2056)]);
                ver = "LAYOUT";
            }
"""
rep(old, new, 'verify')

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss)
bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('control:', bad, 'bytes:', len(s.encode('utf-8')))
