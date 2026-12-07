# -*- coding: utf-8 -*-
"""v1031-netdel 覆盖率探针（一次性、跑完立刻还原）。

目的：回答 NOTES.md §6 要求的"29+8+13 个本地用例里，哪些**真的走进了**新代码"。
做法：把干净的 kernel 拷进本目录用，往新分支里塞计数器，跑完整套件，再从
      `build/netdel_probe/_probe.txt` 读回每个用例的真实进入次数。
**不是**改交付包：跑完 `restore.py` 用逐字节还原 + md5 核对。
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CLEAN = os.path.join(HERE, 'radius.clean.cpp')
TARGET = os.path.join(HERE, '..', '..', 'ops', 'radius', 'v1031-netdel', 'op_kernel', 'radius.cpp')

s = io.open(CLEAN, encoding='utf-8', newline='').read()

DECL = '''// ======== [CORE-BEGIN] ========
static unsigned long gNd_tab = 0, gNd_s2 = 0, gNd_s2t = 0, gNd_s3 = 0;
'''
DUMP = '''namespace {
struct NdDump {
    ~NdDump() {
        FILE *f = fopen("build/netdel_probe/_probe.txt", "a");
        if (f) { fprintf(f, "T%lu S%lu t%lu Y%lu\\n", gNd_tab, gNd_s2, gNd_s2t, gNd_s3); fclose(f); }
    }
} gNd_dump;
}   // namespace
// ======== [CORE-END] ========'''

SUBS = [
    ('// ======== [CORE-BEGIN] ========\n', DECL),
    ('            if (m8) {\n                Adds(ixi[L], ixi[0], (int32_t)(L * st), m8);\n',
     '            if (m8) {\n                Adds(ixi[L], ixi[0], (int32_t)(L * st), m8);\n                ++gNd_tab;\n'),
    ('                        if (need < nvu) {',
     '                        ++gNd_s2;\n                        if (need < nvu) {'),
    ('                        if (mcnt > nvu) { mcnt = nvu; }\n',
     '                        if (mcnt < nvu) { ++gNd_s2t; }\n                        if (mcnt > nvu) { mcnt = nvu; }\n'),
    ('                const float yy0 = nb1 ?',
     '                if (nb1) { ++gNd_s3; }\n                const float yy0 = nb1 ?'),
    ('// ======== [CORE-END] ========', DUMP),
]

for old, new in SUBS:
    k = s.count(old)
    if k != 1:
        sys.exit('锚点命中 %d 次（要求 1）：%r' % (k, old[:60]))
    s = s.replace(old, new)

io.open(TARGET, 'w', encoding='utf-8', newline='\n').write(s)
print('instrumented -> %s  (%d B)' % (TARGET, len(s.encode('utf-8'))))
