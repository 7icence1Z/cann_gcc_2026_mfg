# -*- coding: utf-8 -*-
"""Build ops/radius/v2020-csr-fast from v2019 base + upgraded (no global poolBad)
RadiusGlobalCSR arm taken from v2013 and rewritten for streaming hit-selection.

Run:  python -B build/_make_v2020.py
"""
import os, shutil, hashlib, io, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2019-c2logn-us4clean')
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2013-global-csr', 'op_kernel', 'radius.cpp')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2020-csr-fast')


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, t):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)


# ---------- 1. copy baseline package ----------
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(BASE, DST)

src = rd(SRC)
dstp = os.path.join(DST, 'op_kernel', 'radius.cpp')
base = rd(dstp)

# ---------- 2. extract v2013 CSR regions ----------
hdr_marker = '// ================= [v2013'
load_marker = '// 把 [st, st+len) 的 len 个点'
fn_marker = 'template <int DD, bool FP16, class SyncFn>\n__aicore__ inline bool RadiusGlobalCSR'
p5_marker = '    // ================= 阶段 5：按格处理'
p6_marker = '    // ================= 阶段 6：读本核行区间的 cnt'
end_marker = '#endif  // RADIUS_HAVE_VEC'

i_hdr = src.index(hdr_marker)
i_load = src.index(load_marker)
i_fn = src.index(fn_marker)
i_p5 = src.index(p5_marker)
i_p6 = src.index(p6_marker)
i_end = src.index(end_marker, i_p6) + len(end_marker)

# struct region: from header marker up to (not including) the load-helper comment
struct_old = src[i_hdr:i_load]
# phases 0..4: signature..through sync#3 (exclusive of phase 5)
fn_0_4 = src[i_fn:i_p5]
# phase 6 + instantiations + #endif
tail = src[i_p6:i_end]

# ---------- 3. new struct (pcap 4096, no ox/oy/oz/oj/ordB, +tmp) ----------
NEW_STRUCT = '''// ================= [v2020 · 唯一机制变量] 无全局 `poolBad` 的 40 核全局 CSR 流式命中臂 =================
//   血统：`v2019-c2logn-us4clean` 为底，合入 `v2013-global-csr` 的 40 核 `SyncAll` 全局 CSR 臂并升级阶段 5。
//   与 v2013 的差别（全部落在阶段 5 / 池容量）：
//     ① 删除 `poolBad = neig*align8(mxTot) > pcap` 全局门 ⇒ 拥挤格不再整包回退；
//     ② 池**只按格主序铺一次**，不再做全池 j 序归并、也不再 4 次 `Gather` 重排进 ox/oy/oz/oj
//        （省 64 KB ⇒ `pcap` 2048→4096）；每查询直接向量算 d2 → `CompareScalar` → `GatherMask`
//        抽出真实命中的 j（nh 个），再对这 nh 个 j 做「升序插入 + 满 K 后末位剪枝」取前 K 个；
//     ③ 单格精确候选数 `sumPts > pcap` 时，只把**该格**的查询降级为标量全扫（罕见、有界、非整包回退）。
//   `a.m` 上限 40000 → 131072（容量由 `o + 32 <= 8*m*k` 精确守卫）。
#ifdef RADIUS_HAVE_VEC
struct RadiusCsrNoSync { __aicore__ inline void operator()() const {} };

struct RadiusCsrUB {
    static constexpr int ccap = 1280;    // 格数上限（2D C=1024 / 3D C=1000）+ 余量
    static constexpr int pcap = 4096;    // 候选池 lane 上限（无 ox/oy/oz/oj 后翻倍）
    static constexpr int qblk = 128;     // P5 每次处理的查询块
    static constexpr int pblk = 512;     // 点块扫描块大小
    LocalTensor<int32_t>  cOff {TPosition::VECCALC, 0, ccap};        // 格全局起点（紧排）
    LocalTensor<int32_t>  cMy  {TPosition::VECCALC, 5120, ccap};     // 本核在格内起点
    LocalTensor<int32_t>  cTot {TPosition::VECCALC, 10240, ccap};    // 格内点数
    LocalTensor<int32_t>  qOff {TPosition::VECCALC, 15360, ccap};    // 查询格全局起点
    LocalTensor<int32_t>  qMy  {TPosition::VECCALC, 20480, ccap};
    LocalTensor<int32_t>  qTot {TPosition::VECCALC, 25600, ccap};
    LocalTensor<float>    cAcc {TPosition::VECCALC, 30720, ccap};    // 点直方图累加 / 写指针
    LocalTensor<float>    qAcc {TPosition::VECCALC, 35840, ccap};    // 查询直方图 / 写指针
    LocalTensor<float>    hrow {TPosition::VECCALC, 40960, ccap};    // 本核之前各核计数前缀
    LocalTensor<float>    ppx  {TPosition::VECCALC, 46080, pcap};    // 池（格主序）
    LocalTensor<float>    ppy  {TPosition::VECCALC, 62464, pcap};
    LocalTensor<float>    ppz  {TPosition::VECCALC, 78848, pcap};
    LocalTensor<float>    ppj  {TPosition::VECCALC, 95232, pcap};
    LocalTensor<float>    dd   {TPosition::VECCALC, 111616, pcap};   // d^2 累加
    LocalTensor<float>    tmp  {TPosition::VECCALC, 128000, pcap};   // 距离中转 / top-K 选择缓冲
    LocalTensor<uint8_t>  msk  {TPosition::VECCALC, 144384, pcap / 8};
    LocalTensor<int32_t>  hits {TPosition::VECCALC, 144896, pcap};   // 命中 j（格主序）
    LocalTensor<float>    qcb  {TPosition::VECCALC, 161280, 3 * qblk};
    LocalTensor<float>    qif  {TPosition::VECCALC, 162816, qblk};   // 查询全局号
    LocalTensor<float>    raw  {TPosition::VECCALC, 163328, 3 * pblk};
    LocalTensor<half>     halves{TPosition::VECCALC, 169472, 3 * pblk};
};
static_assert(169472 + 3 * 512 * 2 <= 192512, "v2020 csr UB end");

'''
# keep the two helpers verbatim (they only need the struct above)
helpers = src[i_load:i_fn]

# ---------- 4. patch phases 0..4 ----------
assert 'a.m > 40000' in fn_0_4
fn_0_4 = fn_0_4.replace(
    'if (a.n < 4096 || a.m < 1024 || a.m > 40000) { return false; }',
    'if (a.n < 4096 || a.m < 1024 || a.m > 131072) { return false; }   // [v2020] 40000 → 131072')

gate_old = '''    const int32_t neig = (DD == 2) ? 9 : 27;
    const bool poolBad = ((int64_t)neig * (int64_t)((mxTot + 7) & ~7) > (int64_t)RadiusCsrUB::pcap);
    PipeBarrier<PIPE_ALL>();
    syncAll();                                    // #2b
    if (poolBad) { return false; }'''
assert gate_old in fn_0_4
gate_new = '''    // ---- [v2020] 全局 `poolBad` 门已删除：拥挤格改在阶段 5 内**逐格**精确兜底（绝不整包回退）----
    //   `mxTot` 仍保留仅用于诊断，不参与任何门控。屏障 #2b 保留：40 核一律 7 次 SyncAll、
    //   全部无条件执行（死锁契约与 v2013 逐字相同）。
    (void)neig; (void)mxTot;
    PipeBarrier<PIPE_ALL>();
    syncAll();                                    // #2b'''
# `neig` is declared just above; keep declaration, replace only the gate body
gate_old2 = '''    const int32_t neig = (DD == 2) ? 9 : 27;
    const bool poolBad = ((int64_t)neig * (int64_t)((mxTot + 7) & ~7) > (int64_t)RadiusCsrUB::pcap);
    PipeBarrier<PIPE_ALL>();
    syncAll();                                    // #2b
    if (poolBad) { return false; }'''
fn_0_4 = fn_0_4.replace(gate_old2, '''    const int32_t neig = (DD == 2) ? 9 : 27;
    // ---- [v2020] 全局 `poolBad` 门已删除：拥挤格改在阶段 5 内**逐格**精确兜底（绝不整包回退）----
    //   屏障 #2b 保留：40 核一律 7 次 SyncAll、全部无条件执行（死锁契约与 v2013 逐字相同）。
    (void)neig; (void)mxTot;
    PipeBarrier<PIPE_ALL>();
    syncAll();                                    // #2b''')

# delete the duplicated pSZ write [v2013 L4479]
dup = '''            if (DD == 3) { pSZ[(uint32_t)dst] = vz; }
            pSJ[(uint32_t)dst] = (float)(int32_t)(st + t);
            if (DD == 3) { pSZ[(uint32_t)dst] = vz; }
'''
assert dup in fn_0_4
fn_0_4 = fn_0_4.replace(dup, '''            if (DD == 3) { pSZ[(uint32_t)dst] = vz; }
            pSJ[(uint32_t)dst] = (float)(int32_t)(st + t);
''')

# ---------- 5. new phase 5 ----------
NEW_P5 = '''    // ================= 阶段 5：按格处理（本核拥有 C/40 个格）→ 出 out1 行 + cnt → sync#4 =================
    //   [v2020 · 唯一机制变量] 不再做全池 j 序归并 + 4 次 `Gather` 重排：
    //     · 池按格主序（每格内点本身已是 j 升序，见阶段 4 的写序）铺进 ppx/ppy/ppz/ppj；
    //     · 每查询在整池上向量算 d2 → `CompareScalar` → `GatherMask` 抽出**真实命中**的 j（nh 个）；
    //     · 对这 nh 个 j 做「升序插入 + 满 K 后与末位比较剪枝」取前 K 个 ⇒ 输出恒为 j 升序，
    //       与"全局扫描序 first-K"逐字节一致（含 nh > K 的稠密格、含跨格命中）。
    //     · 单格 sumPts > pcap（极罕见）⇒ 只把该格查询降级为标量全扫，**不整包回退**。
    const int32_t cB = C * (int32_t)a.bid / 40, cE = C * (int32_t)(a.bid + 1) / 40;
    int32_t sCell[27]; int32_t sCnt[27];
    for (int32_t c = cB; c < cE; ++c) {
        const int32_t qn = u.qOff.GetValue((uint32_t)(c + 1)) - u.qOff.GetValue((uint32_t)c);
        if (qn <= 0) { continue; }
        const int32_t cx = c % gx, cy = (c / gx) % gy, cz = (DD == 3) ? (c / gxy) : 0;
        int32_t nsl = 0, used = 0, real = 0;
        for (int32_t dz = -1; dz <= 1; ++dz) {
            if (DD == 2 && dz != 0) { continue; }
            const int32_t z0 = cz + dz;
            if (z0 < 0 || z0 >= gz) { continue; }
            for (int32_t dy = -1; dy <= 1; ++dy) {
                const int32_t y0 = cy + dy;
                if (y0 < 0 || y0 >= gy) { continue; }
                for (int32_t dx = -1; dx <= 1; ++dx) {
                    const int32_t x0 = cx + dx;
                    if (x0 < 0 || x0 >= gx) { continue; }
                    const int32_t cc = x0 + y0 * gx + z0 * gxy;
                    const int32_t ccnt = u.cTot.GetValue((uint32_t)cc);
                    if (ccnt <= 0) { continue; }
                    sCell[nsl] = cc;
                    sCnt[nsl] = ccnt;
                    ++nsl;
                    used += (ccnt + 7) & ~7;
                    real += ccnt;
                }
            }
        }
        const int32_t al64 = (used + 63) & ~63;   // CompareScalar/GatherMask 的 count 必须 64 对齐
        if (real > 0 && al64 <= (int32_t)RadiusCsrUB::pcap) {
            // ---- 池只铺一次（格主序；每行 8 lane 尾投毒，保证向量 lane 不读到脏值）----
            int32_t wr = 0;
            for (int32_t s = 0; s < nsl; ++s) {
                const int32_t ccnt = sCnt[s];
                const int32_t span = (ccnt + 7) & ~7;
                const int32_t cstart = u.cOff.GetValue((uint32_t)sCell[s]);
                Duplicate(u.ppx[wr], POISON, (uint32_t)span);
                Duplicate(u.ppy[wr], POISON, (uint32_t)span);
                Duplicate(u.ppz[wr], POISON, (uint32_t)span);
                Duplicate(u.ppj[wr], -1.0f, (uint32_t)span);
                PipeBarrier<PIPE_ALL>();
                DataCopyPad(u.ppx[wr], gSX[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                DataCopyPad(u.ppy[wr], gSY[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                if (DD == 3) {
                    DataCopyPad(u.ppz[wr], gSZ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                }
                DataCopyPad(u.ppj[wr], gSJ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                PipeBarrier<PIPE_ALL>();
                wr += span;
            }
            const uint32_t al = (uint32_t)al64;
            if (al > (uint32_t)used) {
                // 池只按 8 lane 对齐铺 ⇒ 末段补毒到 64 对齐（CompareScalar 的 count 硬要求）
                Duplicate(u.ppx[used], POISON, al - (uint32_t)used);
                Duplicate(u.ppy[used], POISON, al - (uint32_t)used);
                Duplicate(u.ppz[used], POISON, al - (uint32_t)used);
                Duplicate(u.ppj[used], -1.0f, al - (uint32_t)used);
                PipeBarrier<PIPE_ALL>();
            }
            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB::qblk) {
                const int32_t qm = (qn - qp) < RadiusCsrUB::qblk ? (qn - qp) : RadiusCsrUB::qblk;
                const int32_t qbase = u.qOff.GetValue((uint32_t)c) + qp;
                DataCopyPad(u.qcb[0], gQX[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                DataCopyPad(u.qcb[RadiusCsrUB::qblk], gQY[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                if (DD == 3) {
                    DataCopyPad(u.qcb[2 * RadiusCsrUB::qblk], gQZ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                }
                DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                PipeBarrier<PIPE_ALL>();
                for (int32_t q = 0; q < qm; ++q) {
                    const float qx = u.qcb.GetValue((uint32_t)q);
                    const float qy = u.qcb.GetValue((uint32_t)(RadiusCsrUB::qblk + q));
                    const float qz = (DD == 3) ? u.qcb.GetValue((uint32_t)(2 * RadiusCsrUB::qblk + q)) : 0.0f;
                    const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)q);
                    const int64_t slot = qi * kk;
                    Adds(u.dd, u.ppx, -qx, al);
                    Mul(u.dd, u.dd, u.dd, al);
                    Adds(u.tmp, u.ppy, -qy, al);
                    Mul(u.tmp, u.tmp, u.tmp, al);
                    Add(u.dd, u.dd, u.tmp, al);
                    if (DD == 3) {
                        Adds(u.tmp, u.ppz, -qz, al);
                        Mul(u.tmp, u.tmp, u.tmp, al);
                        Add(u.dd, u.dd, u.tmp, al);
                    }
                    PipeBarrier<PIPE_V>();
                    CompareScalar(u.msk, u.dd, a.r2, CMPMODE::LE, al);
                    PipeBarrier<PIPE_V>();
                    uint64_t nh = 0;
                    GatherMask(u.hits, u.ppj.ReinterpretCast<int32_t>(),
                               u.msk.ReinterpretCast<uint32_t>(), true, al, {1, 1, 0, 0}, nh);
                    PipeBarrier<PIPE_ALL>();
                    const int32_t nhx = (int32_t)nh;
                    int32_t cnt = 0;
                    for (int32_t t = 0; t < nhx; ++t) {
                        const int32_t jj32 = (int32_t)RadiusBitsToFloat((uint32_t)u.hits.GetValue((uint32_t)t));
                        if (a.ignSame && (int64_t)jj32 == qi) { continue; }
                        const float jj = (float)jj32;
                        if (cnt >= (int32_t)kk) {
                            // 已满 K：只与当前末位比较（j 序近似随机 ⇒ 绝大多数命中止步于此）
                            if (jj >= u.tmp.GetValue((uint32_t)((int32_t)kk - 1))) { continue; }
                            int32_t p = (int32_t)kk - 1;
                            while (p > 0 && u.tmp.GetValue((uint32_t)(p - 1)) > jj) {
                                u.tmp.SetValue((uint32_t)p, u.tmp.GetValue((uint32_t)(p - 1)));
                                --p;
                            }
                            u.tmp.SetValue((uint32_t)p, jj);
                        } else {
                            int32_t p = cnt;
                            while (p > 0 && u.tmp.GetValue((uint32_t)(p - 1)) > jj) {
                                u.tmp.SetValue((uint32_t)p, u.tmp.GetValue((uint32_t)(p - 1)));
                                --p;
                            }
                            u.tmp.SetValue((uint32_t)p, jj);
                            ++cnt;
                        }
                    }
                    for (int32_t t = 0; t < cnt; ++t) {
                        a.o1[slot + t] = (int64_t)(int32_t)u.tmp.GetValue((uint32_t)t);
                    }
                    for (int32_t t = cnt; t < (int32_t)kk; ++t) { a.o1[slot + t] = -1; }
                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;
                    PipeBarrier<PIPE_ALL>();
                }
                PipeBarrier<PIPE_ALL>();
            }
        } else if (real > 0) {
            // ---- 超挤格（精确 sumPts > pcap）：只降级**本格**查询为标量全扫（j 升序，first-K 严格）----
            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB::qblk) {
                const int32_t qm = (qn - qp) < RadiusCsrUB::qblk ? (qn - qp) : RadiusCsrUB::qblk;
                const int32_t qbase = u.qOff.GetValue((uint32_t)c) + qp;
                DataCopyPad(u.qcb[0], gQX[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                DataCopyPad(u.qcb[RadiusCsrUB::qblk], gQY[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                if (DD == 3) {
                    DataCopyPad(u.qcb[2 * RadiusCsrUB::qblk], gQZ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                }
                DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                PipeBarrier<PIPE_ALL>();
                for (int32_t q = 0; q < qm; ++q) {
                    const float qx = u.qcb.GetValue((uint32_t)q);
                    const float qy = u.qcb.GetValue((uint32_t)(RadiusCsrUB::qblk + q));
                    const float qz = (DD == 3) ? u.qcb.GetValue((uint32_t)(2 * RadiusCsrUB::qblk + q)) : 0.0f;
                    const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)q);
                    const int64_t slot = qi * kk;
                    int32_t cnt = 0;
                    for (int64_t j = 0; j < n && cnt < (int32_t)kk; ++j) {
                        if (a.ignSame && j == qi) { continue; }
                        float v0 = 0.0f, v1 = 0.0f, v2 = 0.0f;
                        RadiusLoadPoint<DD, FP16>(a.x, j, v0, v1, v2);
                        const float dx = v0 - qx, dy = v1 - qy;
                        float d2 = dx * dx + dy * dy;
                        if (DD == 3) { const float dz = v2 - qz; d2 += dz * dz; }
                        if (d2 <= a.r2) { a.o1[slot + cnt] = j; ++cnt; }
                    }
                    for (int32_t t = cnt; t < (int32_t)kk; ++t) { a.o1[slot + t] = -1; }
                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;
                    PipeBarrier<PIPE_ALL>();
                }
                PipeBarrier<PIPE_ALL>();
            }
        } else {
            // 邻域全空：整格查询空槽
            for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB::qblk) {
                const int32_t qm = (qn - qp) < RadiusCsrUB::qblk ? (qn - qp) : RadiusCsrUB::qblk;
                const int32_t qbase = u.qOff.GetValue((uint32_t)c) + qp;
                DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                PipeBarrier<PIPE_ALL>();
                for (int32_t q = 0; q < qm; ++q) {
                    const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)q);
                    const int64_t slot = qi * kk;
                    for (int32_t t = 0; t < (int32_t)kk; ++t) { a.o1[slot + t] = -1; }
                    pCN[(uint32_t)qi] = 0.0f;
                }
                PipeBarrier<PIPE_ALL>();
            }
        }
    }
    PipeBarrier<PIPE_ALL>();
    syncAll();                                   // #4

'''
# tail (phase 6 + instantiations + #endif) as-is from v2013, but its phase-6 body ends with
# "PipeBarrier<PIPE_ALL>();\n    return true;\n}" — keep verbatim.

NEW_ARM = NEW_STRUCT + helpers + fn_0_4 + NEW_P5 + tail

# ---------- 6. splice into v2020 CORE section ----------
core_end = '// ======== [CORE-END] ========'
assert core_end in base
base = base.replace(core_end, NEW_ARM + '\n' + core_end, 1)

# DevSyncAll thin shell right after namespace close (outside CORE), before KernelRadius
ns = '}  // namespace\n\ntemplate <class DT_X, bool SMALL_US = false>\nclass KernelRadius {'
assert ns in base
base = base.replace(ns, '''}  // namespace

// ---- [v2020] 屏障薄壳：40 核全局 CSR 臂的真实 `SyncAll` 只在这里出现（CORE 段内零出现）----
struct DevSyncAll {
    __aicore__ inline void operator()() const { AscendC::SyncAll(); }
};

template <class DT_X, bool SMALL_US = false>
class KernelRadius {''', 1)

# dispatch inside Process fast path
disp_anchor = '''    if (off == 0 && (kk & 7) == 0) {
        // ---- 快路：旧分法本来就让每条缓存行只有一个写核'''
assert disp_anchor in base
base = base.replace(disp_anchor, '''    if (off == 0 && (kk & 7) == 0) {
        // ---- [v2020 · 唯一机制变量] 40 核全局 CSR 流式邻域臂：D=2 / D=3 各一条，不吃就原路返回 ----
        //   门全部在 CORE 段内（`RadiusGlobalCSR` 开头的标量检查），判据只读 40 核同值量
        //   ⇒ 要么全进、要么全退；本版**没有** `poolBad` 全局门（拥挤格逐格兜底）。
        if (td_.d == 2u) {
            if (td_.isFp16 != 0u) {
                if (RadiusGlobalCSR<2, true>(args_, DevSyncAll{})) { return; }
            } else {
                if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }
            }
        } else if (td_.d == 3u) {
            if (td_.isFp16 != 0u) {
                if (RadiusGlobalCSR<3, true>(args_, DevSyncAll{})) { return; }
            } else {
                if (RadiusGlobalCSR<3, false>(args_, DevSyncAll{})) { return; }
            }
        }
        // ---- 快路：旧分法本来就让每条缓存行只有一个写核''', 1)

wr(dstp, base)

# ---------- 6b. NOTES.md 作为生成物（rmtree+copytree 会把基线 NOTES 拷进来，必须覆盖） ----------
notesp = os.path.join(ROOT, 'build', '_v2020_notes.md')
if os.path.isfile(notesp):
    wr(os.path.join(DST, 'NOTES.md'), rd(notesp))

# ---------- 7. sanity ----------
b = io.open(dstp, 'rb').read()
assert b'\r\n' not in b, 'CRLF leaked'
print('wrote', dstp, len(b), 'bytes', b.count(b'\n'), 'lines')
for k in ['poolBad', 'a.m > 131072', 'RadiusGlobalCSR<2, true>', 'pcap = 4096', 'Gather(u.']:
    print(k, '->', base.count(k))
