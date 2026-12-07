# -*- coding: utf-8 -*-
"""[\ v2227 · 第一步\] `RadiusGlobalCSR` 的**判题同形逐阶段执行面解剖**（bn=40）。

lead 的问题：v2150 模型账说 c4 的 `const` 类占 `546 cycle/q ≈ 194 µs`、点重排 `173 cq ≈ 61 µs`，
而 640 查询 × ~200 候选 / 64 lane 的纯算术只要 ~10 µs ⇒ **差 20 倍的洞在哪一段？**

本脚本不做时间模型，只数**每一类资源在每一个阶段被执行了多少次**（唯一真值源 = 冻结 shim 的
14 个静态计数器 + 排序族 3 个计数器），再用 `OPLAW.md §2` 的价把次数折成 cycle 做**对账**
（折出来的总数必须落回实测 415 µs 附近，否则模型/计数有一个错）。

区段（按 `op_kernel/radius.cpp` 的 6 个阶段注释切）：
  0 entry       1 S2 hist     2 S3 reduce+格表   3 S4 点重排+查询重排
  4 S5 装池/距离/掩码/压实/行写   5 S6 cnt→out0 行写   6 尾部

用法：`python -B build/v2227_arch/anatomy.py`（会建临时包 `ops/radius/v2227-probe-tmp`，跑完自删）
"""
import importlib.util
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', (sys.argv[1] if len(sys.argv) > 1 else 'v2221-s4pack-c4dma'))
DST = os.path.join(ROOT, 'ops', 'radius', 'v2243-probe-tmp')
LOG = os.path.join(ROOT, 'build', 'v2243_c3fast', '_anatomy_c3.log')
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# 16 列（顺序即 dump 顺序）
CN = ['vec', 'bar', 'dc', 'dcc', 'ubR', 'ubW', 'gmR', 'gath',
      'cmp', 'gmsk', 'cvi', 'sf', 'wait', 's32', 'mrg', 'mrgP']
CNAME = dict(zip(CN, [
    '向量指令发射次数', 'PipeBarrier 次数', 'GM->UB 元素数', 'GM->UB 发射次数',
    'UB 标量读 GetValue', 'UB 标量写 SetValue', 'GM 标量读', 'Gather 次数',
    'CompareScalar 次数', 'GatherMask 次数', 'CreateVecIndex 次数',
    'SetFlag 次数', 'WaitFlag 次数', 'Sort32 次数', 'MrgSort 次数', 'MrgSort proposal 数']))

GLOB = r'''
// ===== [v2227 ANATOMY] 逐阶段执行面计数（临时探针包，正式包零字节） =====
#include <cstdio>
static long long gPReg[10][16];
// [v2227] 40 个"核"是 40 条真线程，共享**全局**计数器 ⇒ 每条线程一次快照的 delta 就是**全体 40 核**
//   在该阶段的进度 ⇒ 行 = 40 核合计，不需要再乘/除任何东西（thread_local 版把 40 份重复相加，虚高 40×）。
//   上一级读数里的 ubR = -4 / -6 来自 `PReg(0)` 把**入口之前**的历史也算成一行 ⇒ 现改为"只定基线、不记行"。
static long long gPCur[16];
static long long gPSc[48];
static long long gPMeta[6] = {-1, -1, -1, -1, -1, -1};
static inline void PReg(int id) {
    long long now[16] = {g_n_vec, g_n_bar, g_n_dc, g_n_dcc, g_n_get, g_n_set, g_n_get_gm,
                         g_n_gath, g_n_cmp, g_n_gmsk, g_n_cvi, g_n_sf, g_n_wait,
                         g_sort32_calls, g_mrgsort_calls, g_mrgsort_pairs};
    if (id == 0) {
        for (int k = 0; k < 16; ++k) { gPCur[k] = now[k]; }
        for (int r = 0; r < 10; ++r) { for (int k = 0; k < 16; ++k) { gPReg[r][k] = 0; } }
        return;
    }
    for (int k = 0; k < 16; ++k) { gPReg[id][k] += now[k] - gPCur[k]; gPCur[k] = now[k]; }
}
struct V2227AnatDump {
    ~V2227AnatDump() {
        void *fp = (void *)fopen("__LOG__", "a");
        if (!fp) { return; }
        FILE *f = (FILE *)fp;
        fprintf(f, "META n=%ld m=%ld k=%ld D=%ld f16=%ld\n",
                gPMeta[0], gPMeta[1], gPMeta[2], gPMeta[3], gPMeta[4]);
        fprintf(f, "SC gx=%lld gy=%lld gz=%lld S=%lld cB=%lld cE=%lld cells=%lld qn=%lld"
                   " batches=%lld sum_al=%lld max_al=%lld sum_nb=%lld sum_as=%lld sum_w=%lld"
                   " max_w=%lld nw=%lld sum_used=%lld max_used=%lld nused=%lld sum_aspp=%lld\n",
                gPSc[0], gPSc[1], gPSc[2], gPSc[3], gPSc[4], gPSc[5], gPSc[6], gPSc[7],
                gPSc[8], gPSc[9], gPSc[10], gPSc[11], gPSc[12], gPSc[13],
                gPSc[14], gPSc[15], gPSc[16], gPSc[17], gPSc[18], gPSc[19]);
        fprintf(f, "SC2 ptscat=%lld qscat=%lld sumq=%lld sump=%lld halo=%lld myf=%lld cidC=%lld f16s=%lld\n",
                gPSc[20], gPSc[21], gPSc[22], gPSc[23], gPSc[24], gPSc[25], gPSc[26], gPSc[27]);
        fprintf(f, "SC3 vecOb=%lld vecOnb=%lld elseb=%lld rowB=%lld kk8=%lld isVecO=%lld kk=%lld nq=%lld\n",
                gPSc[28], gPSc[29], gPSc[30], gPSc[31], gPSc[32], gPSc[33], gPSc[34], gPSc[35]);
        for (int r = 0; r < 10; ++r) {
            bool any = false;
            for (int k = 0; k < 16; ++k) { if (gPReg[r][k]) { any = true; } }
            if (!any) { continue; }
            fprintf(f, "R%d", r);
            for (int k = 0; k < 16; ++k) { fprintf(f, " %lld", gPReg[r][k]); }
            fprintf(f, "\n");
        }
        fclose(f);
    }
} gV2227Dump;
'''.replace('__LOG__', LOG.replace('\\', '/'))

# (锚点, 追加在锚点**之后**的语句)  —— 锚点必须全局唯一
INS = [
    # 入口：清基线 + 记形状
    ('    if (a.bid < 0 || a.bid >= 40) { return false; }',
     '\n    PReg(0);\n'
     '    if (gPMeta[0] < 0) { gPMeta[0] = (long long)a.n; gPMeta[1] = (long long)a.m;'
     ' gPMeta[2] = (long long)a.k; gPMeta[3] = (long long)DD; gPMeta[4] = FP16 ? 1 : 0; }\n'),
    # 阶段边界（**必须把锚点原样带上**，否则注释文字变成代码）
    ('// ================= 阶段 2：', 'PReg(1); // [v2227]\n    // ================= 阶段 2：'),
    ('// ================= 阶段 3：', 'PReg(2); // [v2227]\n    // ================= 阶段 3：'),
    ('// ================= 阶段 4：', 'PReg(3); // [v2227]\n    // ================= 阶段 4：'),
    ('// ================= 阶段 5：', 'PReg(4); // [v2227]\n    // ================= 阶段 5：'),
    ('// ================= 阶段 6：', 'PReg(5); gPSc[4] = cB; gPSc[5] = cE; // [v2227]\n    // ================= 阶段 6：'),
    # 网格尺寸（阶段 5 第一句）
    ('const int32_t S = (DD == 2) ? gxy : (gx * gy * gz);',
     'const int32_t S = (DD == 2) ? gxy : (gx * gy * gz);\n'
     '    gPSc[0] = gx; gPSc[1] = gy; gPSc[2] = gz; gPSc[3] = S;'),
    # 每格查询数
    ('if (qn <= 0) { continue; }', 'if (qn <= 0) { continue; }\n'
     '        ++gPSc[6]; gPSc[7] += qn;'),
    # 每批 al
    ('Duplicate(u.ppx, POISON, al);', 'Duplicate(u.ppx, POISON, al);\n'
     '                        ++gPSc[8]; gPSc[9] += al; if (al > gPSc[10]) { gPSc[10] = al; }'),
    # 每批 nb / as / w
    ('const int32_t w = nb * as;', 'const int32_t w = nb * as;\n'
     '                        gPSc[11] += nb; gPSc[12] += as; gPSc[13] += w; ++gPSc[15];\n'
     '                        if (w > gPSc[14]) { gPSc[14] = w; }'),
    # 每格池大小 used（掩码前的候选数）
    ('const int32_t al64 = (used + 63) & ~63;', 'const int32_t al64 = (used + 63) & ~63;\n'
     '        gPSc[16] += used; if (used > gPSc[17]) { gPSc[17] = used; } ++gPSc[18];'),
    # 阶段 4 的**分片真相**：点/查询各被散了几次（远大于 n/m ⇒ 40 核重复做同一份活）
    ('                pSX[(uint32_t)dst] = vx;',
     '                pSX[(uint32_t)dst] = vx; ++gPSc[20];'),
    ('            pQJ[(uint32_t)dst] = (float)(int32_t)(st + t);',
     '            pQJ[(uint32_t)dst] = (float)(int32_t)(st + t); ++gPSc[21];'),
    # 臂标志（40 核同值 ∈ {0,1}）+ 每核点/查询分片大小之和
    ('    LocalTensor<int32_t> sS4 = u.spB.template ReinterpretCast<int32_t>();',
     '    gPSc[24] = useHalo ? 1 : 0; gPSc[25] = myf ? 1 : 0; gPSc[26] = cidCache ? 1 : 0;'
     ' gPSc[27] = f16s ? 1 : 0; gPSc[22] += (int64_t)(q1 - q0); gPSc[23] += (int64_t)(p1 - p0);\n'
     '    LocalTensor<int32_t> sS4 = u.spB.template ReinterpretCast<int32_t>();'),
    # ===== 阶段 6 真相（v2227 追加）：到底跑哪条臂、一批几行 =====
    #   若 vecO_batch>0 ⇒ 阶段 6 是纯向量臂（那 337 cq/q 不可能是标量攒出来的）；
    #   若 else_batch>0 ⇒ 走的是逐行 `dd.GetValue` + `SetValue` 补 -1 的标量臂。
    ('        if (vecOut0) {\n            const uint32_t totN',
     '        if (vecOut0) {\n            { ++gPSc[28]; gPSc[29] += nb; }\n'
     '            const uint32_t totN'),
    ('            Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));       // 整批一次铺 -1',
     '            Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8)); ++gPSc[30];'),
    ('    if (vecOut0) {\n        LocalTensor<int32_t> rOff',
     '    gPSc[31] = rowB; gPSc[32] = kk8; gPSc[33] = vecOut0 ? 1 : 0; gPSc[34] = kk; gPSc[35] = nq;\n'
     '    if (vecOut0) {\n        LocalTensor<int32_t> rOff'),
    # 函数尾（锚点取「最后一道 PIPE_ALL + return true」的完整两行，全局唯一）
    ('    PipeBarrier<PIPE_ALL>();\n    return true;\n}\n\n#ifdef RADIUS_CPU_SHIM',
     '    PReg(6);\n    PipeBarrier<PIPE_ALL>();\n    return true;\n}\n\n#ifdef RADIUS_CPU_SHIM'),
]


def patch(t, pairs):
    for old, new in pairs:
        assert t.count(old) == 1, '锚点命中 %d 次: %r' % (t.count(old), old[:90])
        t = t.replace(old, new)
    return t


def build():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    anchor = 'template <int DD, bool FP16, class SyncFn>\n__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR('
    assert t.count(anchor) == 1, t.count(anchor)
    t = t.replace(anchor, GLOB + '\n' + anchor)
    t = patch(t, INS)
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    if os.path.exists(LOG):
        os.remove(LOG)
    print('探针包 %s' % DST)


def main():
    build()
    rs = os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py')
    spec = importlib.util.spec_from_file_location('run_suite', rs)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    # 字段口径逐字照 `build/v2223_probe/run_case.py`（bns 必须是 tuple）：
    #   name, n, m, d, k, r, dtype, ign, same, hf, bx, by, bns
    CASES = [
        ('an-c3-m512-r6',        16385,   512, 2, 64,  6.0, 'f16', 0, False, 400, 1, 1, (40,)),
        ('an-c3-m512-r34',       16385,   512, 2, 64, 34.0, 'f16', 0, False, 400, 1, 1, (40,)),
        ('an-c3-m1250-r6',       16385,  1250, 2, 64,  6.0, 'f16', 0, False, 400, 1, 1, (40,)),
        ('an-c3-m1250-r34',      16385,  1250, 2, 64, 34.0, 'f16', 0, False, 400, 1, 1, (40,)),
        ('an-c3-m24k-r6',        24576,  1250, 2, 64,  6.0, 'f16', 0, False, 400, 1, 1, (40,)),
    ]
    mod.CASES[:] = CASES
    rc = mod.main(['run_suite.py', os.path.basename(DST)])
    print('\n[a-v2227] 解剖日志 %s' % LOG)
    if os.path.exists(LOG):
        print(io.open(LOG, encoding='utf-8').read())
    shutil.rmtree(DST, ignore_errors=True)
    print('[a-v2227] 临时包已删: %s' % DST)
    return rc


if __name__ == '__main__':
    sys.exit(main() or 0)
