# -*- coding: utf-8 -*-
"""build/v1800_c4acct.py —— c4 cells 臂「逐查询开销」插桩账（bn=40 判题拓扑）。

用法:
    python -X utf8 -B build/v1800_c4acct.py [--pkg=v1791-small-direct-gm]
        [--n=20480] [--m=22100] [--k=64] [--r=2.0] [--side=82.70] [--bn=40]
        [--plain]            # 只编普通版（A/B 用），不插桩

它做什么（**只在内存里**给 kernel/shim 的副本插桩，绝不修改 ops/ 下任何磁盘文件）：
  1. 构造判题 c4 形状的连续均匀盒用例（与 build/v1720_sparse_gate.py 的
     c4-sparse-h37-k64 同分布，只是 m 抬到 22100）；
  2. 分阶段（0=其它 / 1=RadiusCellRows / 2=RadiusCellGroup / 3=RadiusCellExact）
     统计：向量 op 分类条数、CompareScalar、GatherMask、Gather、DataCopy/Pad、
     PipeBarrier（按 PIPE_V / PIPE_ALL 分开）、标量 UB get/set、标量 GM 读/写；
  3. 记录每次 RadiusCellExact 的 used / al、每次 RadiusCellGroup 的 nq、
     每个 cell 的 RadiusCellRows 找到的 size，以及每 cell 的 Exact 次数；
  4. 打印 Σ 与逐查询归一化（分母 = m），并打印 Σsize == m 校验。
"""
import argparse
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass


def load_ab():
    spec = importlib.util.spec_from_file_location('ab2dt', AB)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ab = load_ab()


PROBE = r'''
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include <algorithm>
// 阶段: 0=其它 1=RadiusCellRows 2=RadiusCellGroup 3=RadiusCellExact
static int g_stage = 0;
// op id: 0 Adds 1 Muls 2 Add 3 Sub 4 Maxs 5 Mins 6 Duplicate 7 CompareScalar
//         8 GatherMask 9 Gather 10 DataCopy 11 DataCopyPad 12 SetFlag 13 WaitFlag
//         14 Cast 15 PB<PIPE_V> 16 PB<PIPE_ALL> 17 PB<其它>
//         18 GetValue(UB) 19 SetValue(UB) 20 GetValue(GM) 21 RadiusLoadPoint 22 GM 标量存
static long long g_c[4][24];
static long long g_cells = 0, g_rows_calls = 0, g_group_calls = 0, g_exact_calls = 0;
static long long g_size_sum = 0, g_size_max = 0, g_size_over512 = 0;
static long long g_q_visits = 0, g_exact_lanes = 0, g_used_sum = 0, g_al_max = 0;
static long long g_used_gt2048 = 0, g_used_ge4096 = 0;
static long long g_load_calls = 0, g_load_lanes = 0;
static long long g_loadc[4], g_loadl[4];
static long long g_flush_cap = 0, g_probe_cnt = 0;
static long long g_tile_ok = 0, g_neg_stores = 0, g_scalar_q = 0, g_scalar_hits = 0;
static long long g_hit_sum = 0, g_pad_q = 0, g_pad_lanes = 0;
static long long g_cell_exact[512];
static int g_cur_cell = 0;
static int g_exact_nq = 0;
static long long g_castlanes = 0;
static long long g_Thist[8];
static long long g_gath_lanes = 0, g_gathl[4];
static long long g_dc_bytes = 0, g_dcb[4];
static long long g_dcpad_bytes = 0, g_dcpadb[4];
static long long g_hitpads = 0;
static long long g_gm_lanes = 0, g_gml[4];
static std::vector<int> g_nqs, g_sizes, g_useds, g_als;
static std::vector<int> g_rec_nq, g_rec_used, g_rec_al;

struct V1800Print {
    ~V1800Print() {
        std::sort(g_sizes.begin(), g_sizes.end());
        std::sort(g_useds.begin(), g_useds.end());
        std::sort(g_als.begin(), g_als.end());
        std::sort(g_nqs.begin(), g_nqs.end());
        auto pct = [](const std::vector<int> &v, double f) -> long long {
            if (v.empty()) { return -1; }
            size_t i = (size_t)(f * (double)(v.size() - 1) + 0.5);
            return (long long)v[i];
        };
        fprintf(stderr, "ACCT cells=%lld rows_calls=%lld group_calls=%lld exact_calls=%lld load_calls=%lld\n",
                g_cells, g_rows_calls, g_group_calls, g_exact_calls, g_load_calls);
        fprintf(stderr, "ACCT size_sum=%lld size_max=%lld size_gt512=%lld size_min=%lld size_med=%lld size_p90=%lld\n",
                g_size_sum, g_size_max, g_size_over512,
                g_sizes.empty() ? -1 : (long long)g_sizes.front(), pct(g_sizes, 0.5), pct(g_sizes, 0.9));
        fprintf(stderr, "ACCT nq_min=%lld nq_med=%lld nq_max=%lld\n",
                g_nqs.empty() ? -1 : (long long)g_nqs.front(), pct(g_nqs, 0.5),
                g_nqs.empty() ? -1 : (long long)g_nqs.back());
        fprintf(stderr, "ACCT used_sum=%lld used_max=%lld used_min=%lld used_med=%lld used_p90=%lld used_gt2048=%lld used_ge4096=%lld al_max=%lld al_sum=%lld\n",
                g_used_sum, g_useds.empty() ? -1 : (long long)g_useds.back(),
                g_useds.empty() ? -1 : (long long)g_useds.front(), pct(g_useds, 0.5), pct(g_useds, 0.9),
                g_used_gt2048, g_used_ge4096, g_al_max, g_exact_lanes);
        fprintf(stderr, "ACCT flush_cap=%lld probe_tests=%lld visits=%lld hitsum=%lld tile_ok=%lld neg_stores=%lld scalar_q=%lld scalar_hits=%lld pad_q=%lld pad_lanes=%lld load_lanes=%lld castlanes=%lld\n",
                g_flush_cap, g_probe_cnt, g_q_visits, g_hit_sum, g_tile_ok, g_neg_stores,
                g_scalar_q, g_scalar_hits, g_pad_q, g_pad_lanes, g_load_lanes, g_castlanes);
        for (size_t i = 0; i < g_rec_nq.size(); ++i) {
            fprintf(stderr, "ACCTR %d %d %d\n", g_rec_nq[i], g_rec_used[i], g_rec_al[i]);
        }
        fprintf(stderr, "ACCTH %lld %lld %lld %lld\n", g_Thist[1], g_Thist[2], g_Thist[3], g_Thist[4]);
        fprintf(stderr, "ACCTD gath_lanes=%lld dc_bytes=%lld dcpad_bytes=%lld hitpads=%lld gm_lanes=%lld\n",
                g_gath_lanes, g_dc_bytes, g_dcpad_bytes, g_hitpads, g_gm_lanes);
        for (int s = 0; s < 4; ++s) {
            fprintf(stderr, "ACCTD%d gathl=%lld dcb=%lld dcpadb=%lld gml=%lld\n", s, g_gathl[s], g_dcb[s], g_dcpadb[s], g_gml[s]);
        }
        for (int s = 0; s < 4; ++s) {
            fprintf(stderr, "ACCTS %d", s);
            for (int k = 0; k < 23; ++k) { fprintf(stderr, " %lld", g_c[s][k]); }
            fprintf(stderr, " %lld %lld\n", g_loadc[s], g_loadl[s]);
        }
        fprintf(stderr, "ACCTC");
        for (int i = 0; i < 512; ++i) { if (!g_cell_exact[i]) { break; } fprintf(stderr, " %lld", g_cell_exact[i]); }
        fprintf(stderr, "\n");
    }
};
static V1800Print g_printer;
'''


def count1(src, anchor, n=1):
    c = src.count(anchor)
    assert c == n, 'anchor count %d != %d: %r' % (c, n, anchor[:90])
    return src


def ins_before(src, anchor, text, n=1):
    count1(src, anchor, n)
    i = src.find(anchor)
    return src[:i] + text + src[i:]


def ins_after(src, anchor, text, n=1):
    count1(src, anchor, n)
    i = src.find(anchor)
    j = i + len(anchor)
    return src[:j] + text + src[j:]


def ins_func_head(src, sig, text):
    """在函数签名后第一个 '{' 之后插入（稳妥，不依赖换行/缩进）。"""
    count1(src, sig, 1)
    i = src.find(sig)
    j = src.index('{', i)
    return src[:j + 1] + text + src[j + 1:]


def sub1(src, old, new, n=1):
    count1(src, old, n)
    return src.replace(old, new, 1)


def instrument_shim(shim):
    """给 shim 副本的标量访问 / 屏障加阶段计数（只加 ++ 语句，不改语义）。"""
    shim = sub1(shim,
                'T GetValue(uint32_t i) const { ++g_n_get; return p[i]; }',
                'T GetValue(uint32_t i) const { ++g_n_get; ++g_c[g_stage][18]; return p[i]; }')
    shim = sub1(shim,
                'void SetValue(uint32_t i, T v) { ++g_n_set; p[i] = v; }',
                'void SetValue(uint32_t i, T v) { ++g_n_set; ++g_c[g_stage][19]; p[i] = v; }')
    shim = sub1(shim,
                'T GetValue(uint32_t i) const { ++g_n_get_gm; return p[i]; }',
                'T GetValue(uint32_t i) const { ++g_n_get_gm; ++g_c[g_stage][20]; return p[i]; }')
    shim = sub1(shim,
                'template <int32_t P> inline void PipeBarrier() { ++g_n_bar; }',
                'template <int32_t P> inline void PipeBarrier() { ++g_n_bar; ++g_c[g_stage][15+P]; }')
    return shim


VEC_WRAP = r'''
template<class... A> inline void V_Adds(A&&... a) { ++g_c[g_stage][0]; AscendC::Adds(static_cast<A&&>(a)...); }
template<class... A> inline void V_Mul(A&&... a) { ++g_c[g_stage][1]; AscendC::Mul(static_cast<A&&>(a)...); }
template<class... A> inline void V_Muls(A&&... a) { ++g_c[g_stage][1]; AscendC::Muls(static_cast<A&&>(a)...); }
template<class... A> inline void V_Add(A&&... a) { ++g_c[g_stage][2]; AscendC::Add(static_cast<A&&>(a)...); }
template<class... A> inline void V_Sub(A&&... a) { ++g_c[g_stage][3]; AscendC::Sub(static_cast<A&&>(a)...); }
template<class... A> inline void V_Maxs(A&&... a) { ++g_c[g_stage][4]; AscendC::Maxs(static_cast<A&&>(a)...); }
template<class... A> inline void V_Mins(A&&... a) { ++g_c[g_stage][5]; AscendC::Mins(static_cast<A&&>(a)...); }
template<class... A> inline void V_Dup(A&&... a) { ++g_c[g_stage][6]; AscendC::Duplicate(static_cast<A&&>(a)...); }
template<class... A> inline void V_Cmp(A&&... a) { ++g_c[g_stage][7]; AscendC::CompareScalar(static_cast<A&&>(a)...); }
template<class... A> inline void V_Gath(A&&... a) { ++g_c[g_stage][9]; AscendC::Gather(static_cast<A&&>(a)...); }
template<class... A> inline void V_Dc(A&&... a) { ++g_c[g_stage][10]; AscendC::DataCopy(static_cast<A&&>(a)...); }
template <typename T> inline void V_Gm(LocalTensor<T> dst, const LocalTensor<T> &src,
                                      const LocalTensor<uint32_t> &mask, bool srcMode, uint32_t calCount,
                                      GatherMaskParams gp, uint64_t &selectCnt) {
    ++g_c[g_stage][8];
    AscendC::GatherMask(dst, src, mask, srcMode, calCount, gp, selectCnt);
}
template <typename T> inline void V_Dcp(GlobalTensor<T> dst, const LocalTensor<T> &src, DataCopyExtParams p) {
    ++g_c[g_stage][11];
    AscendC::DataCopyPad(dst, src, p);
}
template <typename T> inline void V_Dcp(LocalTensor<T> dst, const GlobalTensor<T> &src,
                                        DataCopyExtParams p, DataCopyPadExtParams<T> pp) {
    ++g_c[g_stage][11];
    AscendC::DataCopyPad(dst, src, p, pp);
}
template <AscendC::HardEvent E> inline void V_Sf(int32_t a) { ++g_c[g_stage][12]; AscendC::SetFlag<E>(a); }
template <AscendC::HardEvent E> inline void V_Wf(int32_t a) { ++g_c[g_stage][13]; AscendC::WaitFlag<E>(a); }
#define Adds V_Adds
#define Muls V_Muls
#define Mul V_Mul
#define Add V_Add
#define Sub V_Sub
#define Maxs V_Maxs
#define Mins V_Mins
#define Duplicate V_Dup
#define CompareScalar V_Cmp
#define GatherMask V_Gm
#define Gather V_Gath
#define DataCopy V_Dc
#define DataCopyPad V_Dcp
#define SetFlag V_Sf
#define WaitFlag V_Wf
'''

# Cast 不能被宏包（核心自己在 FPGATE_LAND 下重载了 int64 版本）⇒ 在调用点前面加计数
CAST_ANCHORS = [
    'Cast(u.o0tie, u.i32tie, RoundMode::CAST_NONE, tot);',
    'Cast(u.cvtie, u.idtie, RoundMode::CAST_ROUND, tot);',
    'Cast(u.o1tie, u.cvtie, RoundMode::CAST_NONE, tot);',
]


def instrument_core(core):
    # ---- 阶段边界 ----
    core = ins_func_head(core, 'int RadiusCellRows(const RadiusCoreArgs', ' ++g_rows_calls; g_stage = 1;')
    core = ins_func_head(core, 'int RadiusCellExact(const RadiusCoreArgs', ' ++g_exact_calls; int _ps = g_stage; g_stage = 3;')
    core = ins_func_head(core, 'void RadiusCellGroup(const RadiusCoreArgs', ' ++g_group_calls; g_nqs.push_back(nq); g_exact_nq = nq; int _pg = g_stage; g_stage = 2;')
    core = ins_func_head(core, 'void RadiusCellLoad(RadiusCellUB', ' ++g_load_calls; g_load_lanes += len; ++g_loadc[g_stage]; g_loadl[g_stage] += len;')
    # Rows 出口：size 分布
    core = ins_before(core, '    return found;\n}',
                      ' g_sizes.push_back(found); g_size_sum += found; if (found > g_size_max) { g_size_max = found; }'
                      ' if (found > 512) { ++g_size_over512; } g_stage = 0;')
    # Exact 出口：恢复阶段
    core = ins_before(core, '    return pending;\n}', ' g_stage = _ps;')
    # Exact 入口：used / al 分布 + 每 cell 的 Exact 次数
    core = ins_after(core, '    const int al = (used+63)&~63;',
                     ' g_useds.push_back(used); g_als.push_back(al); g_used_sum += used; g_exact_lanes += al;'
                     ' g_rec_nq.push_back(g_exact_nq); g_rec_used.push_back(used); g_rec_al.push_back(al);'
                     ' if (al > g_al_max) { g_al_max = al; } if (used > 2048) { ++g_used_gt2048; }'
                     ' if (used >= 4096) { ++g_used_ge4096; }'
                     ' if (g_cur_cell >= 0 && g_cur_cell < 512) { ++g_cell_exact[g_cur_cell]; }')
    # shim 的 int64/int32 Cast 是标量循环（真机是向量 op）⇒ 单独记账，从 UB 标量访问里扣掉
    for a in ('    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }',
              '    for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }'):
        core = ins_before(core, a, ' g_castlanes += (long long)count;')
    # Exact 里每查询访问数
    core = ins_after(core, '            const int q = q0 + qq;', ' ++g_q_visits;')
    core = ins_before(core, '        if (count>0 && used+need>u.capacity) {', ' ++g_flush_cap;\n')
    core = ins_before(core, '        if (used > u.packet) {', ' ++g_probe_cnt;\n')
    # 命中段
    core = ins_before(core, '            if (canTile && count == 0 && ((int)nh >= kk || isLast)) {',
                      ' g_hit_sum += (long long)nh;\n')
    core = ins_after(core, '                    ++hitCnt;', ' ++g_tile_ok;')
    core = ins_before(core, '                        for (int j = wr; j < wr8; ++j) {',
                      ' ++g_pad_q; g_pad_lanes += (wr8-wr);\n')
    core = ins_before(core, '            for (int j=0; j<(int)nh && count<a.k; ++j) {', ' ++g_scalar_q;\n')
    core = ins_after(core, '                int id = (int)ids.GetValue(j);', ' ++g_scalar_hits;')
    core = ins_before(core, '                a.o0[i*a.k+count] = i;', ' ++g_c[g_stage][22];\n')
    core = ins_before(core, '                a.o1[i*a.k+count] = id;', ' ++g_c[g_stage][22];\n')
    for a in CAST_ANCHORS:
        core = ins_before(core, a, ' ++g_c[g_stage][14];\n')
    # ---- [v1810 增补] Load 里的解交错 Gather lane 数与 GM→UB DMA 字节数 ----
    core = ins_before(core,
                      '        for (int d=0; d<DD; ++d) { Gather(u.plane(d), u.raw, u.stride, 4u*d, (uint32_t)bulk); }',
                      ' g_gath_lanes += (long long)bulk*DD; ++g_gathl[g_stage];\n')
    core = ins_before(core, '            DataCopy(u.raw, gm[start*DD], bulk*DD);',
                      ' g_dc_bytes += (long long)bulk*DD*4; ++g_dcb[g_stage];\n')
    core = ins_before(core, '            DataCopy(u.halves, gm[start*DD], bulk*DD);',
                      ' g_dc_bytes += (long long)bulk*DD*2; ++g_dcb[g_stage];\n')
    for a in ('                DataCopyPad(g0, u.o0tie[hqq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});',
              '                DataCopyPad(g1, u.o1tie[hqq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});'):
        core = ins_before(core, a, ' g_dcpad_bytes += (long long)kk*8; ++g_dcpadb[g_stage];\n')
    core = ins_before(core, '            for (int h = 0; h < hitCnt; ++h) {', ' g_hitpads += hitCnt;\n')
    # [v1810 增补] GatherMask lane：rows
    core = ins_before(core, "        GatherMask(u.hits, u.stride.ReinterpretCast<int32_t>(), words, true, (uint32_t)len, {1,1,0,0}, count);",
                      ' g_gm_lanes += len; ++g_gml[g_stage];\n')
    # [v1810 增补] GatherMask lane：group-probe
    core = ins_before(core, "            GatherMask(u.dist.ReinterpretCast<int32_t>(),u.work.ReinterpretCast<int32_t>(),",
                      ' g_gm_lanes += len; ++g_gml[g_stage];\n')
    # [v1810 增补] GatherMask lane：group-compact
    core = ins_before(core, "                GatherMask(dest,u.plane(d).ReinterpretCast<int32_t>(),mask,true,(uint32_t)len,{1,1,0,0},count);",
                      ' g_gm_lanes += len; ++g_gml[g_stage];\n')
    # [v1810 增补] GatherMask lane：group-id
    core = ins_before(core, "            GatherMask(u.packed(3)[used].ReinterpretCast<int32_t>(),u.work.ReinterpretCast<int32_t>(),",
                      ' g_gm_lanes += len; ++g_gml[g_stage];\n')
    # [v1810 增补] GatherMask lane：exact
    core = ins_before(core, "            GatherMask(u.hits, u.packed(3).ReinterpretCast<int32_t>(), u.mask.ReinterpretCast<uint32_t>(),",
                      ' g_gm_lanes += used; ++g_gml[g_stage];\n')
    # Group：y 坐标标量 GM 读 + 尾补 -1 的 GM 标量存
    core = ins_before(core, '        RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),p[0],p[1],p[2]);',
                      ' ++g_c[g_stage][21];\n')
    core = ins_before(core, 'a.o0[slot+j]=-1; a.o1[slot+j]=-1;', ' g_neg_stores += 2; ')
    core = ins_before(core, '    for (int q=0; q<nq; ++q) {\n        int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;',
                      ' g_stage = 2;')
    # 每 cell 边界
    core = ins_before(core, '        int bin[3]={cell%width[0]',
                      ' ++g_cells; g_cur_cell = (int)g_cells - 1;'
                      ' if (g_cur_cell >= 0 && g_cur_cell < 512) { g_cell_exact[g_cur_cell] = 0; }\n')
    core = ins_after(core, '                RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<512 ? size-first : 512);',
                     ' g_stage = 0;')
    return core


def compose(pkg, probe, tag, outd):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    kpath = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    core = ab.SIM.extract_core(kpath)
    if probe:
        shim = instrument_shim(shim)
        core = instrument_core(core)
        parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, PROBE, shim,
                 '\nusing namespace AscendC;', VEC_WRAP,
                 '#define RADIUS_HAVE_VEC 1', core, drv]
    else:
        parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
                 '\nusing namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(outd, '_tu_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(outd, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    print('  编译 OK: %s_%s.exe' % (pkg, tag))
    return exe


NAMES = ['Adds', 'Muls', 'Add', 'Sub', 'Maxs', 'Mins', 'Duplicate', 'CompareScalar',
         'GatherMask', 'Gather', 'DataCopy', 'DataCopyPad', 'SetFlag', 'WaitFlag',
         'Cast', 'PB_V', 'PB_ALL', 'PB_oth', 'GetUB', 'SetUB', 'GetGM', 'LoadPt', 'GMstore']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pkg', default='v1791-small-direct-gm')
    ap.add_argument('--n', type=int, default=20480)
    ap.add_argument('--m', type=int, default=22100)
    ap.add_argument('--k', type=int, default=64)
    ap.add_argument('--r', type=float, default=2.0)
    ap.add_argument('--side', type=float, default=82.70)
    ap.add_argument('--bn', type=int, default=40)
    ap.add_argument('--plain', action='store_true')
    ap.add_argument('--dim', type=int, default=2)
    a = ap.parse_args()

    outd = os.path.join(HERE, 'v1800_c4acct')
    os.makedirs(outd, exist_ok=True)
    ab.CASE = os.path.join(outd, '_case_%d.txt' % os.getpid())

    np = __import__('numpy')
    rng = np.random.default_rng(1800)
    gx = (rng.random((a.n, a.dim)) * a.side).astype('float32')
    gy = (rng.random((a.m, a.dim)) * a.side).astype('float32')
    case = ab.REF._mk_case(gx, gy, a.r, a.k, [0, a.n], [0, a.m], ignore_same=False, dtype='f32')

    exP = compose(a.pkg, True, 'P', outd)
    oP = os.path.join(outd, '%s.probe.txt' % a.pkg)
    rP, eP = ab.run(exP, case, oP, a.bn)
    if rP is None:
        print('运行失败(probe):', eP[:400])
        return 1
    if not a.plain:
        exA = compose(a.pkg, False, 'A', outd)
        oA = os.path.join(outd, '%s.ref.txt' % a.pkg)
        rA, eA = ab.run(exA, case, oA, a.bn)
        if rA is None:
            print('运行失败(plain):', eA[:400])
            return 1
        print('  逐字节 A(plain)==B(probe): %s' % (rA == rP))
        if rA != rP:
            for t in range(min(len(rA), len(rP))):
                if rA[t] != rP[t]:
                    print('  首个差异 @ byte %d' % t)
                    break
            return 1

    d = {}
    recs = []
    for ln in eP.split('\n'):
        ln = ln.strip()
        if ln.startswith('ACCTR '):
            p = [int(x) for x in ln[6:].split()]
            recs.append(p)
            continue
        if ln.startswith('ACCT '):
            for it in ln[5:].split():
                k, v = it.split('=', 1)
                d[k] = int(v)
        elif ln.startswith('ACCTD%d' % 1) or ln.startswith('ACCTD%d' % 2) or ln.startswith('ACCTD%d' % 3) or ln.startswith('ACCTD%d' % 0):
            p = ln.split(None, 1)
            s = int(p[0][5:])
            for it in p[1].split():
                k, v = it.split('=', 1)
                d['d%d_%s' % (s, k)] = int(v)
        elif ln.startswith('ACCTD '):
            for it in ln[6:].split():
                k, v = it.split('=', 1)
                d[k] = int(v)
        elif ln.startswith('ACCTS '):
            p = ln[6:].split()
            d['stage%d' % int(p[0])] = [int(x) for x in p[1:]]
        elif ln.startswith('ACCTC'):
            d['cell_exact'] = [int(x) for x in ln[5:].split()] if len(ln) > 5 else []

    m = a.m
    nqsum = sum(r[0] for r in recs)
    wu = sum(r[0] * r[1] for r in recs) / float(nqsum or 1)
    wa = sum(r[0] * r[2] for r in recs) / float(nqsum or 1)
    # shim 的 int64/int32 Cast 是标量循环（真机是向量 op）⇒ 从 UB 标量访问计数里扣掉
    ub_get = [0, 0, 0, 0]
    ub_set = [0, 0, 0, 0]
    for s in (1, 2, 3):
        ub_get[s] = d['stage%d' % s][18]
        ub_set[s] = d['stage%d' % s][19]
    castn = d['castlanes']
    ub_get[3] -= castn
    ub_set[3] -= castn

    print('')
    print('== c4 形状 N=%d M=%d K=%d r=%.3f side=%.2f bn=%d ==' % (a.n, a.m, a.k, a.r, a.side, a.bn))
    print('cells=%d (每核 %.2f)  rows_calls=%d group_calls=%d exact_calls=%d load_calls=%d'
          % (d['cells'], d['cells'] / float(a.bn), d['rows_calls'], d['group_calls'],
             d['exact_calls'], d['load_calls']))
    print('Rows: size(min/med/p90/max)=%d/%d/%d/%d  Σsize=%d (m=%d, %s)  size>512=%d'
          % (d['size_min'], d['size_med'], d['size_p90'], d['size_max'], d['size_sum'], m,
             'OK' if d['size_sum'] == m else 'MISMATCH', d['size_gt512']))
    print('Group: nq(min/med/max)=%d/%d/%d  calls=%d' % (d['nq_min'], d['nq_med'], d['nq_max'], d['group_calls']))
    print('Exact: used(min/med/p90/max)=%d/%d/%d/%d  al_max=%d  used>2048=%d  used>=4096=%d'
          % (d['used_min'], d['used_med'], d['used_p90'], d['used_max'], d['al_max'],
             d['used_gt2048'], d['used_ge4096']))
    print('按 nq 加权的每查询量: used=%.1f  al=%.1f  (Σnq=%d)' % (wu, wa, nqsum))
    print('每 cell: Exact 次=%.3f  Group 次=%.3f  CellLoad 次=%.1f  Σal=%.0f'
          % (d['exact_calls'] / float(d['cells']), d['group_calls'] / float(d['cells']),
             d['load_calls'] / float(d['cells']), d['al_sum'] / float(d['cells'])))
    print('flush_cap=%d probe_tests=%d visits=%d hitsum=%d tile_ok=%d neg_stores=%d pad_q=%d pad_lanes=%d castlanes=%d'
          % (d['flush_cap'], d['probe_tests'], d['visits'], d['hitsum'], d['tile_ok'], d['neg_stores'],
             d['pad_q'], d['pad_lanes'], castn))
    print('')
    print('DMA/Gather 量（本机插桩计数，不含任何价）:')
    print('  Gather(解交错) lanes=%d (每查询 %.1f)  Rows=%d Group=%d Exact=%d  [最后三项=调用次数]'
          % (d['gath_lanes'], d['gath_lanes'] / float(m),
             d['d1_gathl'], d['d2_gathl'], d['d3_gathl']))
    print('  DataCopy GM→UB bytes=%d (每查询 %.1f B)  Rows=%d Group=%d  [含 MTE2 硬排空 0.077 次/查询]'
          % (d['dc_bytes'], d['dc_bytes'] / float(m), d['d1_dcb'], d['d2_dcb']))
    print('  DataCopyPad 落盘 bytes=%d (每查询 %.1f B)  次数(hitpads)=%d'
          % (d['dcpad_bytes'], d['dcpad_bytes'] / float(m), d['hitpads']))
    print('  CellLoad 次数/车道: Rows=%d/%d  Group=%d/%d'
          % (d['stage1'][23], d['stage1'][24], d['stage2'][23], d['stage2'][24]))
    print('  GatherMask lane=%d (每查询 %.1f)  调用 Rows=%d Group=%d Exact=%d'
          % (d['gm_lanes'], d['gm_lanes'] / float(m),
             d['d1_gml'], d['d2_gml'], d['d3_gml']))
    print('')
    hdr = '%-14s %9s %9s %9s %9s %10s' % ('op', 'Rows', 'Group', 'Exact', 'Σ', 'Σ/query')
    print(hdr)
    for k, nm in enumerate(NAMES):
        tot = sum(d['stage%d' % s][k] for s in (1, 2, 3))
        vv = [d['stage%d' % s][k] for s in (1, 2, 3)]
        if tot:
            print('%-14s %9d %9d %9d %9d %10.3f' % (nm, vv[0], vv[1], vv[2], tot, tot / float(m)))
    print('%-14s %9d %9d %9d %9d %10.3f' % ('UBget', ub_get[1], ub_get[2], ub_get[3],
                                            ub_get[1] + ub_get[2] + ub_get[3],
                                            (ub_get[1] + ub_get[2] + ub_get[3]) / float(m)))
    print('%-14s %9d %9d %9d %9d %10.3f' % ('UBset', ub_set[1], ub_set[2], ub_set[3],
                                            ub_set[1] + ub_set[2] + ub_set[3],
                                            (ub_set[1] + ub_set[2] + ub_set[3]) / float(m)))
    print('')
    # ---- OPLAW 计价账（价来自 build/cb01/root/OPLAW.md / FACTS.md，非本次实测）----
    P_VEC, P_GMSK, P_BAR, P_UB, P_GM = 73.0, 88.0, 1.04, 7.4, 73.0
    nops = sum(d['stage%d' % s][k] for s in (1, 2, 3) for k in (0, 1, 2, 3, 4, 5, 6, 7))
    ngmsk = sum(d['stage%d' % s][8] for s in (1, 2, 3))
    ncast = sum(d['stage%d' % s][14] for s in (1, 2, 3))
    nbar = sum(d['stage%d' % s][k] for s in (1, 2, 3) for k in (15, 16, 17))
    nub = (ub_get[1] + ub_get[2] + ub_get[3]) + (ub_set[1] + ub_set[2] + ub_set[3])
    ngm = sum(d['stage%d' % s][20] for s in (1, 2, 3)) + sum(d['stage%d' % s][21] for s in (1, 2, 3))
    items = [('向量 op(A/Mul/Add/Cmp/Dup)', nops, P_VEC), ('GatherMask', ngmsk, P_GMSK),
             ('Cast(真机=向量)', ncast, P_VEC), ('PipeBarrier', nbar, P_BAR),
             ('UB 标量 get/set', nub, P_UB), ('GM 标量读', ngm, P_GM)]
    tot_sites = 0.0
    print('%-30s %10s %10s %12s' % ('OPLAW 分项', '次数/查询', '单价', 'cycle/查询'))
    for nm, cnt, price in items:
        v = cnt / float(m) * price
        tot_sites += v
        print('%-30s %10.3f %10.2f %12.1f' % (nm, cnt / float(m), price, v))
    print('%-30s %10s %10s %12.1f' % ('账面小计', '', '', tot_sites))
    judge_us, per_core_q = 551.681, m / float(a.bn)
    print('')
    print('实测 c4 = %.3f µs (v1791 判题读数)，每核查询 %.1f ⇒ 每查询 %.4f µs' % (judge_us, per_core_q, judge_us / per_core_q))
    for ghz in (1.8, 2.0):
        cyc = judge_us / per_core_q * 1000.0 * ghz
        print('  每查询 cycles @%.1f GHz = %.0f  (每候选点 used=%.0f ⇒ %.2f cycle/候选；账面 %.0f ⇒ 残差 %.0f = %.0f%%)'
              % (ghz, cyc, wu, cyc / wu, tot_sites, cyc - tot_sites, 100.0 * (cyc - tot_sites) / cyc))
    return 0


if __name__ == '__main__':
    sys.exit(main())
