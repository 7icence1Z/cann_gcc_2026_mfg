# -*- coding: utf-8 -*-
"""机制触达探针：把 v2221-s4pack-c4dma 复制成**临时**包 ops/radius/v2221-probe-tmp，
在 S4PACK 的五个点上加计数（文件级全局 + 析构写一行日志），用同一个 v2202 门禁跑 34 用例，
证明「打包存 / 单面 DMA / 坡道解交 / 标量尾」真的执行了。

⚠️ v2202 门禁用 **40 个 std::thread** 忠实模拟 40 个 AIV（见 run_suite.py L85-91）⇒
   计数**必须每核独占一格**（按 `a.bid` 索引），否则 ++ 竞争会丢数。本脚本第一版就是共享
   计数器，实测 c3 档 pack=9421/8600 而 pts=16385（同一份代码两次不同读数）——那是丢数，不是机制没跑。

只读正式合包；临时包用完即删。正式合包一个字节都不动。
"""
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2221-probe-tmp')
LOG = os.path.join(ROOT, 'build', 'v2221_s4pack', '_probe.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

NC = 40

HEAD = r'''
// ===== [v2221 PROBE] S4PACK 机制触发计数（仅临时探针包，不进正式合包）=====
//   门禁用 40 个 std::thread 跑 40 个 AIV ⇒ 每个核只写自己那一格 `a.bid`，无 ++ 竞争。
#include <cstdio>
static long gPn[NC], gPm[NC], gPk[NC], gPD[NC], gPF[NC];
static unsigned long long gPramp[NC], gPpts[NC], gPpack[NC], gPpackF[NC],
                          gPdma[NC], gPgat[NC], gPrun[NC], gPtail[NC], gPq[NC];
struct V2221ProbeDump {
    ~V2221ProbeDump() {
        void *fp = (void *)fopen("__LOG__", "a");
        if (!fp) { return; }
        unsigned long long tR = 0, tP = 0, tK = 0, tF = 0, tD = 0, tG = 0, tRun = 0, tT = 0, tQ = 0;
        int nCore = 0, nPack = 0, nF = 0;
        unsigned long long kP = 0, kF = 0;
        long key0 = -1, key1 = -1, key2 = -1, key3 = -1, key4 = -1;
        for (int i = 0; i < NC; ++i) {
            if (gPramp[i] == 0 && gPpack[i] == 0 && gPpackF[i] == 0 && gPpts[i] == 0) { continue; }
            ++nCore;
            if (key0 < 0) { key0 = gPn[i]; key1 = gPm[i]; key2 = gPk[i]; key3 = gPD[i]; key4 = gPF[i]; }
            tR += gPramp[i]; tP += gPpts[i]; tK += gPpack[i]; tF += gPpackF[i];
            tD += gPdma[i]; tG += gPgat[i]; tRun += gPrun[i]; tT += gPtail[i]; tQ += gPq[i];
            if (gPpack[i] > 0) { ++nPack; if (gPpack[i] > kP) { kP = gPpack[i]; } }
            if (gPpackF[i] > 0) { ++nF; if (gPpackF[i] > kF) { kF = gPpackF[i]; } }
        }
        fprintf((FILE *)fp, "[v2221 S4PACK PROBE] n=%ld m=%ld k=%ld D=%ld f16=%ld cores=%d\n",
                key0, key1, key2, key3, key4, nCore);
        fprintf((FILE *)fp, "  ramp_built=%llu scatter_pts=%llu packed_store=%llu (cores_with_pack=%d, "
                            "max/core=%llu) floatplane_store=%llu (cores=%d, max/core=%llu)\n",
                tR, tP, tK, nPack, kP, tF, nF, kF);
        fprintf((FILE *)fp, "  dma_run=%llu ramp_gather=%llu run=%llu unpacked_tail_pts=%llu "
                            "sum_nq=%llu (== m? %d)\n",
                tD, tG, tRun, tT, tQ, (tQ == (unsigned long long)key1) ? 1 : 0);
        fclose((FILE *)fp);
    }
} gPd;
'''.replace('__LOG__', LOG.replace('\\', '/')).replace('NC', str(NC))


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
    anchor = 'struct RadiusCoreArgs {'
    assert t.count(anchor) == 1, 'core 起点锚点命中 %d 次' % t.count(anchor)
    t = t.replace(anchor, HEAD + '\n' + anchor)
    probes = [
        # 每核独占一格 + 记形状（KEY 五行写自己那格，无共享）
        ('    const float POISON = 1.0e30f;\n'
         '    __gm__ uint8_t *b0 = reinterpret_cast<__gm__ uint8_t *>(a.o0);\n',
         '    const float POISON = 1.0e30f;\n'
         '    __gm__ uint8_t *b0 = reinterpret_cast<__gm__ uint8_t *>(a.o0);\n'
         '    const int pidx = (int)a.bid;\n'
         '    gPn[pidx] = (long)a.n; gPm[pidx] = (long)a.m; gPk[pidx] = (long)a.k;\n'
         '    gPD[pidx] = (int)DD; gPF[pidx] = (int)FP16;\n'),
        # ① 坡道预建（每核一次）
        ('        PipeBarrier<PIPE_ALL>();                       // V 写坡道 → 阶段 5 的 `Gather` 读\n',
         '        ++gPramp[pidx];\n'
         '        PipeBarrier<PIPE_ALL>();                       // V 写坡道 → 阶段 5 的 `Gather` 读\n'),
        # ② 阶段 4 打包存（逐点：3 存 → 2 存的那一存）
        ('                pXY[(uint32_t)dst] = (uint32_t)RadiusF32ToF16Bits(vx) |\n',
         '                ++gPpack[pidx];\n'
         '                pXY[(uint32_t)dst] = (uint32_t)RadiusF32ToF16Bits(vx) |\n'),
        # ②b 旧 float 双面路径（f16 档必须为 0：否则布局混写）
        ('                pSX[(uint32_t)dst] = vx;\n'
         '                pSY[(uint32_t)dst] = vy;\n            }\n',
         '                ++gPpackF[pidx];\n'
         '                pSX[(uint32_t)dst] = vx;\n'
         '                pSY[(uint32_t)dst] = vy;\n            }\n'),
        # ②c 散射点数（分母：pack 应与它逐点相等）
        ('    LocalTensor<int32_t> sS4 = u.spB.template ReinterpretCast<int32_t>();      // [v2056] 光环 S 计数\n'
         '    for (int64_t st = p0; st < p1; st += (int64_t)RadiusCsrUB<DD>::pblk) {\n',
         '    LocalTensor<int32_t> sS4 = u.spB.template ReinterpretCast<int32_t>();      // [v2056] 光环 S 计数\n'
         '    gPpts[pidx] += (unsigned long long)(p1 - p0);\n'
         '    for (int64_t st = p0; st < p1; st += (int64_t)RadiusCsrUB<DD>::pblk) {\n'),
        # ②d 查询散射点数（门禁 ⑳ 的 `Σnq == m`）；锚点带上前一行 `PipeBarrier` 以区分光环孪生循环
        ('    PipeBarrier<PIPE_ALL>();\n    for (int64_t st = q0; st < q1;',
         '    PipeBarrier<PIPE_ALL>();\n'
         '    gPq[pidx] += (unsigned long long)(q1 - q0);\n'
         '    for (int64_t st = q0; st < q1;'),
        # ③ 阶段 5 单面 DMA（逐 run）
        ('                        DataCopy(p32[so[s - s0]], gXY[(uint32_t)cst[s]],\n',
         '                        ++gPdma[pidx];\n'
         '                        DataCopy(p32[so[s - s0]], gXY[(uint32_t)cst[s]],\n'),
        # ④ 每 run：解交次数 / 标量尾点数
        ('                        const int32_t dp0 = dof[s - s0];\n',
         '                        const int32_t dp0 = dof[s - s0];\n'
         '                        ++gPrun[pidx]; gPtail[pidx] += (unsigned long long)(ccnt - bulk);\n'),
        # ⑤ 坡道 Gather 解交（逐块）
        ('                            Gather(u.ppy[dp0 + t0], u.ppz, rE, 4u, (uint32_t)ch);\n',
         '                            Gather(u.ppy[dp0 + t0], u.ppz, rE, 4u, (uint32_t)ch);\n'
         '                            ++gPgat[pidx];\n'),
    ]
    t = patch(t, 'probe', probes)
    with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    if os.path.exists(LOG):
        os.remove(LOG)
    print('探针包已生成: %s（日志 %s）' % (DST, LOG))


if __name__ == '__main__':
    main()
