# -*- coding: utf-8 -*-
"""给 _acc_v273b.py 插一段 DUMP（诊断用）。幂等。"""
P = r'build\_acc_v273b.py'
t = open(P, encoding='utf-8').read()
if 'DUMP shift' in t:
    print('已存在，跳过')
else:
    old = '        // (2) 汇总'
    add = '''        if (getenv("DUMP") != 0 && si <= 1) {
            printf("DUMP shift=%lld low64=%lld baseline=%lld\\n",
                   (long long)shift, (long long)(((uintptr_t)g_out) % 64), (long long)baseline);
            for (int64_t i = 0; i < 24 && i < 2 * g_E; ++i) {
                printf("  slot %lld low=%lld absline=%lld ln=%lld winner=%d cnt=%d\\n",
                       (long long)i, (long long)(((uintptr_t)(g_out + i)) % 64),
                       (long long)(((uintptr_t)(g_out + i)) >> 6),
                       (long long)((((uintptr_t)(g_out + i)) >> 6) - (uintptr_t)baseline),
                       winner[(size_t)i], wcnt[(size_t)i]);
            }
        }

'''
    assert t.count(old) == 1, t.count(old)
    t = t.replace(old, add + old)
    open(P, 'w', encoding='utf-8', newline='\n').write(t)
    print('已插入 DUMP')
