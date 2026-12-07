# -*- coding: utf-8 -*-
"""[v2223] 判题同形插桩：把待测包复制成**临时**包 `ops/radius/v2223-probe-tmp`，
在 spOK 臂上注入三个计数器，然后由 run_case.py 用**判题拓扑形状**（bn=40，m=25600）

要回答的三个问题（本机 34 用例全部 m<=1600 ⇒ `nb==1`，批化路径零覆盖）：
  Q1  判题同形下 spOK 臂每批的 `nb` 直方图（`nb>=2` 才算"批化路径真跑"）；
  Q2  同一批内 `nb` 条查询的**行号是否连续**（决定"整批一次 DataCopyPad"能不能合并）；
  Q3  本核处理了多少批 / 多少查询（摊销分母）。

只读正式包；临时包用完即删。正式包一个字节都不碰。
"""
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2223-c4c5-break')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2223-probe-tmp')
LOG = os.path.join(ROOT, 'build', 'v2223_probe', '_probe.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

HEAD = r'''
// ===== [v2223 PROBE] spOK 臂批化触达计数（仅临时探针包，不进正式包）=====
#include <cstdio>
static unsigned long long gPbatch = 0;          // spOK 臂批次数
static unsigned long long gPq = 0;              // spOK 臂查询条数（= Σnb）
static unsigned long long gPnb[20] = {0};       // nb 直方图
static unsigned long long gPconsec = 0;         // 批内行号**连续**的批次
static unsigned long long gPmiss = 0;           // nb>=2 的批次
static long long gPqiv[20] = {0};
static long gPn = -1, gPm = -1, gPk = -1, gPD = -1, gPF = -1;
struct V2223ProbeDump {
    ~V2223ProbeDump() {
        void *fp = (void *)fopen("__LOG__", "a");
        if (!fp) { return; }
        fprintf((FILE *)fp, "n=%ld m=%ld k=%ld D=%ld f16=%ld | batches=%llu qs=%llu nb_ge2=%llu consec=%llu\n",
                gPn, gPm, gPk, gPD, gPF, gPbatch, gPq, gPmiss, gPconsec);
        fprintf((FILE *)fp, "  nb:");
        for (int i = 0; i < 20; ++i) { if (gPnb[i]) { fprintf((FILE *)fp, " %d:%llu", i, gPnb[i]); } }
        fprintf((FILE *)fp, "\n");
        fclose((FILE *)fp);
    }
} gPd;
'''.replace('__LOG__', LOG.replace('\\', '/'))


def patch(text, probes):
    for old, new in probes:
        assert text.count(old) == 1, '锚点命中 %d 次: %r' % (text.count(old), old[:80])
        text = text.replace(old, new)
    return text


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    with io.open(kp, encoding='utf-8', newline='') as f:
        t = f.read()
    anchor = 'struct RadiusCoreArgs {'
    assert t.count(anchor) == 1
    t = t.replace(anchor, HEAD + '\n' + anchor)
    probes = [
        # Q1/Q3：spOK 臂批入口（批首那一次 `Duplicate(u.dd,-1,w)` 之后）
        ('                        Duplicate(u.dd, -1.0f, (uint32_t)w);\n'
         '                        PipeBarrier<PIPE_V>();\n'
         '                        LocalTensor<int32_t> ddI = u.dd.template ReinterpretCast<int32_t>();',
         '                        ++gPbatch; gPq += (unsigned long long)nb;\n'
         '                        if (nb >= 0 && nb < 20) { ++gPnb[nb]; }\n'
         '                        if (nb >= 2) { ++gPmiss; }\n'
         '                        if (gPn < 0) { gPn = (long)a.n; gPm = (long)a.m; gPk = (long)a.k;'
         ' gPD = (long)DD; gPF = (long)FP16; }\n'
         '                        Duplicate(u.dd, -1.0f, (uint32_t)w);\n'
         '                        PipeBarrier<PIPE_V>();\n'
         '                        LocalTensor<int32_t> ddI = u.dd.template ReinterpretCast<int32_t>();'),
        # Q2：记行号
        ('                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;\n'
         '                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }\n'
         '                        }\n'
         '                    } else {',
         '                            pCN[(uint32_t)qi] = (float)(int32_t)cnt;\n'
         '                            if (tq < 20) { gPqiv[tq] = (long long)qi; }\n'
         '                            if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }\n'
         '                        }\n'
         '                        if (nb >= 2) {\n'
         '                            bool cc = true;\n'
         '                            for (int32_t t2 = 0; t2 + 1 < nb; ++t2) {\n'
         '                                if (gPqiv[t2 + 1] != gPqiv[t2] + 1) { cc = false; }\n'
         '                            }\n'
         '                            if (cc) { ++gPconsec; }\n'
         '                        }\n'
         '                    } else {'),
    ]
    t = patch(t, probes)
    with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    if os.path.exists(LOG):
        os.remove(LOG)
    print('探针包: %s' % DST)
    print('日志  : %s' % LOG)


if __name__ == '__main__':
    main()
