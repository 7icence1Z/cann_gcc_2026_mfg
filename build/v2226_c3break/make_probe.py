# -*- coding: utf-8 -*-
"""机制触达探针：把 v2226-c3-break 复制成**临时**包 ops/radius/v2226-probe-tmp，
在三道刀的门上新加**每核独占**计数（40 个 std::thread 跑 40 个 AIV ⇒ 不能共享 ++），
用同一个 v2202 门禁跑 34 用例，证明 `csr-c3-d2k64-f16`（判题拓扑 bn=40）**100% 命中新路**。

判据（由 run_probe.py 校验）：
  ① 活跃核数 == 40，且**每一个**活跃核 packP==1 / scanHist==1（概率性分支要求全核命中）；
  ② 阶段 4 走 `u.raw` 旧路的点数 == 0；走打包面的点数 == 本核点数；
  ③ Cast 产出的 half 数 == 2 × 总点数（打包面逐点覆盖）；
  ④ 老 40 步链的迭代数 == 0（点侧 + 查询侧）；
  ⑤ cid 向量搬覆盖点数 == 总点数，老逐点 SetValue 次数 == 0；
  ⑥ Σnq == m。

只读正式合包；临时包用完即删。正式合包一个字节都不动。
"""
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2226-c3-break')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2226-probe-tmp')
LOG = os.path.join(ROOT, 'build', 'v2226_c3break', '_probe.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

NC = 40

HEAD = r'''
// ===== [v2226 PROBE] 三道刀的机制触发计数（仅临时探针包，不进正式合包）=====
//   门禁用 40 个 std::thread 跑 40 个 AIV ⇒ 每核只写自己那一格 `a.bid`，无 ++ 竞争。
#include <cstdio>
static long gPn[NC], gPm[NC], gPk[NC], gPD[NC], gPF[NC], gPBid[NC];
static unsigned long long gPpack[NC], gPscan[NC], gPcast[NC], gPcastL[NC],
                          gPpts[NC], gPq[NC], gPs4pk[NC], gPs4raw[NC],
                          gPscanpt[NC], gPscanq[NC], gPoldpt[NC], gPoldq[NC],
                          gPcid[NC], gPcidold[NC], gPcidq[NC], gPcidqold[NC];
struct V2226ProbeDump {
    ~V2226ProbeDump() {
        void *fp = (void *)fopen("__LOG__", "a");
        if (!fp) { return; }
        unsigned long long tPack = 0, tScan = 0, tCast = 0, tCastL = 0, tPts = 0, tQ = 0;
        unsigned long long tPk4 = 0, tRaw = 0, tSpt = 0, tSq = 0, tOpt = 0, tOq = 0;
        unsigned long long tCid = 0, tCidOld = 0, tCidQ = 0, tCidQOld = 0;
        int nActive = 0, nPack = 0, nScan = 0;
        long k0 = -1, k1 = -1, k2 = -1, k3 = -1, k4 = -1;
        for (int i = 0; i < NC; ++i) {
            if (gPpts[i] == 0 && gPq[i] == 0) { continue; }
            ++nActive;
            if (k0 < 0 && gPBid[i] != 0) { k0 = gPn[i]; k1 = gPm[i]; k2 = gPk[i]; k3 = gPD[i]; k4 = gPF[i]; }
            tPack += gPpack[i]; tScan += gPscan[i];
            tCast += gPcast[i]; tCastL += gPcastL[i];
            tPts += gPpts[i]; tQ += gPq[i];
            tPk4 += gPs4pk[i]; tRaw += gPs4raw[i];
            tSpt += gPscanpt[i]; tSq += gPscanq[i];
            tOpt += gPoldpt[i]; tOq += gPoldq[i];
            tCid += gPcid[i]; tCidOld += gPcidold[i];
            tCidQ += gPcidq[i]; tCidQOld += gPcidqold[i];
            if (gPpack[i] > 0) { ++nPack; }
            if (gPscan[i] > 0) { ++nScan; }
        }
        fprintf((FILE *)fp, "[v2226 PROBE] n=%ld m=%ld k=%ld D=%ld f16=%ld active_cores=%d\n",
                k0, k1, k2, k3, k4, nActive);
        fprintf((FILE *)fp, "  PACKV   gate_cores=%d/%d cast_calls=%llu cast_halfs=%llu pts=%llu "
                            "s4_packed=%llu s4_rawpath=%llu\n",
                nPack, nActive, tCast, tCastL, tPts, tPk4, tRaw);
        fprintf((FILE *)fp, "  HISTSCAN gate_cores=%d/%d scan_pt=%llu scan_q=%llu "
                            "oldchain_pt=%llu oldchain_q=%llu\n",
                nScan, nActive, tSpt, tSq, tOpt, tOq);
        fprintf((FILE *)fp, "  CIDMOV  vec_pts=%llu old_setvalue_pts=%llu vec_q=%llu old_q=%llu\n",
                tCid, tCidOld, tCidQ, tCidQOld);
        fprintf((FILE *)fp, "  sum_nq=%llu (== m? %d)\n", tQ, (tQ == (unsigned long long)k1) ? 1 : 0);
        fclose((FILE *)fp);
    }
} gPd;
'''.replace('__LOG__', LOG.replace('\\', '/')).replace('NC', str(NC))


def patch(text, tag, pairs):
    for old, new in pairs:
        n = text.count(old)
        assert n == 1, '%s: 锚点命中 %d 次: %r' % (tag, n, old[:90])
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

    gate = ('    const bool scanHist = (V2226_HISTSCAN != 0) && shHist && (DD == 2) && FP16 && (!kW)'
            ' && ((80 * sLenMax) <= (8 * 1024));\n')
    pairs = [
        # ⓪ `pidx` 放在函数最前（阶段 2 的 Cast / cid 搬要用）
        ('    const float POISON = 1.0e30f;\n'
         '    __gm__ uint8_t *b0 = reinterpret_cast<__gm__ uint8_t *>(a.o0);\n',
         '    const float POISON = 1.0e30f;\n'
         '    __gm__ uint8_t *b0 = reinterpret_cast<__gm__ uint8_t *>(a.o0);\n'
         '    const int pidx = (int)a.bid;\n'),
        # ① 门值 + 形状（每核一格）
        (gate,
         gate +
         '    gPBid[pidx] = 1; gPn[pidx] = (long)a.n; gPm[pidx] = (long)a.m; gPk[pidx] = (long)a.k;\n'
         '    gPD[pidx] = (int)DD; gPF[pidx] = (int)FP16;\n'
         '    if (packP) { ++gPpack[pidx]; }\n'
         '    if (scanHist) { ++gPscan[pidx]; }\n'),
        # ② Cast（每点块一次，产 2*len 个 half）
        ('        if (packP) {\n'
         '            Cast(pkH[(uint32_t)(2 * pkBase + 2 * pb0)], u.raw, RoundMode::CAST_RINT, (uint32_t)(2 * len));\n',
         '        if (packP) {\n'
         '            ++gPcast[pidx]; gPcastL[pidx] += (unsigned long long)(2 * len);\n'
         '            Cast(pkH[(uint32_t)(2 * pkBase + 2 * pb0)], u.raw, RoundMode::CAST_RINT, (uint32_t)(2 * len));\n'),
        # ③ 点侧扫描 / 老链（用写回 `sr` 行做判别：点侧那行带尾注释，查询侧没有）
        ('                    const int32_t sr = (r == 0) ? 39 : (r - 1);   // row 0 = tot；row r = incl[r-1]\n',
         '                    ++gPscanpt[pidx];\n'
         '                    const int32_t sr = (r == 0) ? 39 : (r - 1);   // row 0 = tot；row r = incl[r-1]\n'),
        ('Duplicate(u.cAcc, 0.0f, (uint32_t)sLen);',
         '++gPoldpt[pidx]; Duplicate(u.cAcc, 0.0f, (uint32_t)sLen);'),
        # ④ 查询侧扫描 / 老链
        ('                    const int32_t sr = (r == 0) ? 39 : (r - 1);\n',
         '                    ++gPscanq[pidx];\n'
         '                    const int32_t sr = (r == 0) ? 39 : (r - 1);\n'),
        ('Duplicate(u.qAcc, 0.0f, (uint32_t)sLen);',
         '++gPoldq[pidx]; Duplicate(u.qAcc, 0.0f, (uint32_t)sLen);'),
        # ⑤ cid 向量搬（点侧）
        ('            Adds(cidP[(uint32_t)(cidBase + pb0)], u.cidA, (int32_t)0, (uint32_t)len);\n',
         '            Adds(cidP[(uint32_t)(cidBase + pb0)], u.cidA, (int32_t)0, (uint32_t)len);\n'
         '            gPcid[pidx] += (unsigned long long)len;\n'),
        ('                cidP.SetValue((uint32_t)(cidBase + pb0 + t2), u.cidA.GetValue((uint32_t)t2));\n',
         '                cidP.SetValue((uint32_t)(cidBase + pb0 + t2), u.cidA.GetValue((uint32_t)t2));\n'
         '                ++gPcidold[pidx];\n'),
        # ⑥ 查询侧：**故意不向量化**（基址 `cidBase+npt` 非 32 B 对齐）⇒ 这里只确认真走了标量存
        ('                cidP.SetValue((uint32_t)(cidBase + (int32_t)npt + qb0 + t2),\n',
         '                ++gPcidqold[pidx];\n'
         '                cidP.SetValue((uint32_t)(cidBase + (int32_t)npt + qb0 + t2),\n'),
        # ⑦ 阶段 4 走哪条读路（逐点）+ 分母
        ('            // [v2226 · PACKV] 打包档不再逐点读 `u.raw` 的两个 fp32 分量（省 14.8 cycle/点）\n',
         '            if (packP) { ++gPs4pk[pidx]; } else { ++gPs4raw[pidx]; }\n'
         '            // [v2226 · PACKV] 打包档不再逐点读 `u.raw` 的两个 fp32 分量（省 14.8 cycle/点）\n'),
        ('    LocalTensor<int32_t> sS4 = u.spB.template ReinterpretCast<int32_t>();      // [v2056] 光环 S 计数\n',
         '    LocalTensor<int32_t> sS4 = u.spB.template ReinterpretCast<int32_t>();      // [v2056] 光环 S 计数\n'
         '    gPpts[pidx] += (unsigned long long)(p1 - p0);\n'),
        # ⑧ Σnq 分母（查询散射循环；带前缀 PipeBarrier 以区别于阶段 2 的孪生循环）
        ('    PipeBarrier<PIPE_ALL>();\n    for (int64_t st = q0; st < q1;',
         '    PipeBarrier<PIPE_ALL>();\n'
         '    gPq[pidx] += (unsigned long long)(q1 - q0);\n'
         '    for (int64_t st = q0; st < q1;'),
    ]
    t = patch(t, 'probe', pairs)
    with io.open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    if os.path.exists(LOG):
        os.remove(LOG)
    print('探针包已生成: %s（日志 %s）' % (DST, LOG))


if __name__ == '__main__':
    main()
