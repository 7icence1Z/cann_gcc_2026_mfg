# -*- coding: utf-8 -*-
"""机制触达探针：把 v2220-harvest-pack 复制成**临时**包 ops/radius/v2220-probe-tmp，
在三个新分支上各加一行计数器（文件级全局 + 析构时写一行日志），
用同一个 v2202 门禁跑一遍 34 用例，然后读计数，证明「新分支真的被执行了」。

只读正式合包；临时包用完即删（由调用方删除）。正式合包一个字节都不动。
"""
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2220-harvest-pack')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2220-probe-tmp')
LOG = os.path.join(ROOT, 'build', 'v2220_harvest', '_probe.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

HEAD = r'''
// ===== [v2220 PROBE] 机制触发计数（仅临时探针包，不进正式合包）=====
#include <cstdio>
static unsigned long long gPe1 = 0, gPe1q = 0, gPe2 = 0, gPe2b = 0;
static unsigned long long gPe3 = 0, gPe3bad = 0, gPe3t2 = 0, gPe3low = 0;
static unsigned long long gPe3tail = 0, gPe3pref = 0, gPe3hit = 0;
static unsigned long long gPe2gate[16] = {0};
static long gPal = -1, gPas = -1;
static long gP1al = -1, gP1as = -1;
static long gPn = -1, gPm = -1;
static long gPk = -1, gPD = -1, gPF = -1;
static void V2220ProbeRec(long n, long m, long k, int d, int f) {
    if (gPn < 0) { gPn = n; gPm = m; gPk = k; gPD = d; gPF = f; }
}
struct V2220ProbeDump {
    ~V2220ProbeDump() {
        void *fp = (void *)fopen("__LOG__", "a");
        if (!fp) { return; }
        fprintf((FILE *)fp, "n=%ld m=%ld k=%ld D=%ld f16=%ld | e1_as_ne_al=%llu e1_calls=%llu "
                    "e2_qtailB=%llu e2_else_arm=%llu | e3_ladder=%llu e3_bad=%llu e3_t2=%llu "
                    "e3_low=%llu e3_tail=%llu e3_tail_pref=%llu e3_hit=%llu\n",
                gPn, gPm, gPk, gPD, gPF,
                gPe1, gPe1q, gPe2, gPe2b, gPe3, gPe3bad, gPe3t2,
                gPe3low, gPe3tail, gPe3pref, gPe3hit);
        fprintf((FILE *)fp, "  al=%ld as=%ld al1=%ld as1=%ld | gate[!kW|nb>=2|nb*as<=pcap|2nbkk8<=pcap]=", gPal, gPas, gP1al, gP1as);
        for (int q = 0; q < 16; ++q) { fprintf((FILE *)fp, " %d:%llu", q, gPe2gate[q]); }
        fprintf((FILE *)fp, "\n");
        fclose((FILE *)fp);
    }
} gPd;
'''.replace('__LOG__', LOG.replace('\\', '/'))


def patch(text, tag, probes):
    for old, new in probes:
        assert text.count(old) == 1, '%s: 锚点命中 %d 次: %r' % (tag, text.count(old), old[:70])
        text = text.replace(old, new)
    return text


def main():
    if os.path.isdir(DST):
        print('删除上次残留临时包: %s' % DST)
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    with io.open(kp, encoding='utf-8', newline='') as f:
        t = f.read()
    # 1) 文件级全局 + 析构日志：必须落在 `extract_core` 保留的区段内
    #    （实测它从 `struct RadiusCoreArgs {` 起才保留），所以锚在那之前插。
    anchor = 'struct RadiusCoreArgs {'
    assert t.count(anchor) == 1, 'core 起点锚点命中 %d 次' % t.count(anchor)
    t = t.replace(anchor, HEAD + '\n' + anchor)
    probes = [
        # E1：`as` 与 `al` 不同（= 走了 c3 还原闸）
        ('                const int32_t as = ((DD == 2) && FP16 && (al > 0u))',
         '                ++gPe1q;\n'
         '                V2220ProbeRec((long)a.n, (long)a.m, (long)a.k, (int)DD, (int)FP16);\n'
         '                const int32_t as = ((DD == 2) && FP16 && (al > 0u))'),
        # E1 生效判定（紧跟 `as` 声明块之后：拿 `as` 与 v2217 的 `as=al` 口径比）
        ('                    const int32_t w = nb * as;',
         '                if (as != ((al > 0u) ? (int32_t)al : 256)) { ++gPe1; if (gP1al < 0) { gP1al = (long)al; gP1as = (long)as; } }\n'
         '                    const int32_t w = nb * as;'),
        # E2：`!spOK` 臂入口 + `qTailB` 命中 + 四道门的位图
        ('                    } else {\n'
         '                    // ===== [v2195 · C4BATCH]',
         '                    } else {\n'
         '                    ++gPe2b;\n'
         '                    { int32_t gg = (kW ? 0 : 1) | ((nb >= 2) ? 2 : 0) |'
         ' ((nb * as) <= (int32_t)RadiusCsrUB<DD>::pcap ? 4 : 0) |'
         ' ((2 * nb * kk8) <= (int32_t)RadiusCsrUB<DD>::pcap ? 8 : 0); ++gPe2gate[gg & 15];\n'
         '                      if (gPal < 0) { gPal = (long)al; gPas = (long)as; } }\n'
         '                    // ===== [v2195 · C4BATCH]'),
        ('                    if (qTailB) {\n'
         '                        if (qsArm) {',
         '                    if (qTailB) {\n'
         '                        ++gPe2;\n'
         '                        if (qsArm) {'),
        # E3：慢路阶梯
        ('        int32_t still[GRP];\n'
         '        int32_t stillh[GRP];',
         '        ++gPe3; gPe3bad += (unsigned long long)nbad;\n'
         '        int32_t still[GRP];\n'
         '        int32_t stillh[GRP];'),
        ('        if (alN >= 2048u) {\n'
         '            for (int32_t b0 = 0; b0 < nstill; b0 += 2) {',
         '        if (alN >= 2048u) {\n'
         '            ++gPe3t2;\n'
         '            for (int32_t b0 = 0; b0 < nstill; b0 += 2) {'),
        ('        for (int32_t lb = 0; lb < nlow; ++lb) {\n'
         '            const int32_t nm0 = (int32_t)(low[lb] >> 16);',
         '        gPe3low += (unsigned long long)nlow;\n'
         '        for (int32_t lb = 0; lb < nlow; ++lb) {\n'
         '            const int32_t nm0 = (int32_t)(low[lb] >> 16);\n'
         '            ++gPe3tail; if (nm0 > 0) { ++gPe3pref; }'),
        ('                int32_t h = h0;\n'
         '                for (int32_t u0 = nm0; u0 < nu && h < kk32; u0 += 4) {',
         '                int32_t h = h0;\n'
         '                if (nm0 > 0) { ++gPe3hit; }\n'
         '                for (int32_t u0 = nm0; u0 < nu && h < kk32; u0 += 4) {'),
    ]
    t = patch(t, 'probe', probes)
    with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    if os.path.exists(LOG):
        os.remove(LOG)
    print('探针包已生成: %s（日志 %s）' % (DST, LOG))


if __name__ == '__main__':
    main()
