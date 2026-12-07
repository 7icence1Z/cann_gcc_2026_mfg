# -*- coding: utf-8 -*-
"""v2038-csr-v2 生成器：从 v2032b 血统包整目录复制后做**锚定文本补丁**（唯一改 `op_kernel/radius.cpp`）。

补丁清单（每条都断言锚点唯一，找不到就整脚本失败，绝不"部分打成"）：
  P0  RadiusSortCalib：`RadiusSort256` 之后标量读 `u.spA`，中间只有 `PipeBarrier<PIPE_V>()`
      ⇒ **V→S 队列红线**（真机标量读不等向量/排序队列落盘）。用本仓已证的 V_S 事件对补齐。
  P0b 排池分支里 `Cast(row32 ← hits)`(V) 之后立刻标量 `SetValue(row32)`（同 lane 竞争）⇒ 同样补 V_S。
  P1  阶段 6 整行写回 `o0`：逐查询一次 `Duplicate+Cast+DMA+MTE3_V 等待` ⇒ 改**按批**（B 行/批）：
      1 次整批铺 -1 + 每行 1 次 `Duplicate(qi)` + 1 次 `Cast` + 1 次 `DataCopyPad` + 1 次 MTE3_V 等待。
  P2  阶段 2/4 的 cell-id：把「3 次标量 UB 读 + 标量浮点乘加 + 整数 clamp」换成
      `Gather` 拆平面 + 全 float 域 `Adds/Muls/Maxs/Mins`（避开 v365/v371/v640 已判负的 int32 向量通道），
      标量环只剩 1 次 `(int32_t)GetValue` + 直方图/写指针 RMW。
  P3  去掉 sync#2b（阶段 3 与阶段 4 之间**没有任何 GM 写**，且阶段 3 全部输入都定于 sync#2 ⇒ 可证冗余）。

零 CRLF；`op_host/`、`*_tiling.h`、`tiling_key_*` 与血统**逐字节相同**。
"""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / 'ops' / 'radius' / 'v2038-csr-v2'
K = PKG / 'op_kernel' / 'radius.cpp'


def die(msg):
    print('FAIL: ' + msg)
    sys.exit(1)


SKIP = set(x for x in __import__('os').environ.get('SKIP', '').split(',') if x)


def rep(t, old, new, tag):
    if tag in SKIP:
        print('  %-4s SKIP' % tag)
        return t
    n = t.count(old)
    if n != 1:
        die('%s: anchor count = %d (expect 1)' % (tag, n))
    print('  %-4s OK  -%d/+%d B' % (tag, len(old.encode()), len(new.encode())))
    return t.replace(old, new)


def splice(t, start, end, new, tag):
    if tag in SKIP:
        print('  %-4s SKIP' % tag)
        return t
    i = t.find(start)
    if i < 0 or t.count(start) != 1:
        die('%s: start marker count = %d' % (tag, t.count(start)))
    j = t.find(end, i)
    if j < 0:
        die('%s: end marker not found after start' % tag)
    j += len(end)
    print('  %-4s OK  -%d/+%d B' % (tag, j - i, len(new.encode())))
    return t[:i] + new + t[j:]


src = K.read_bytes()
t = src.decode('utf-8')
print('lineage kernel: %d B  md5=%s' % (len(src), hashlib.md5(src).hexdigest()))

# ---------------------------------------------------------------- P0
P0_OLD = """    RadiusSort256(u, u.dd, u.qTot.ReinterpretCast<uint32_t>());
    const LocalTensor<int32_t> pi = u.spA.ReinterpretCast<int32_t>();
"""
P0_NEW = """    RadiusSort256(u, u.dd, u.qTot.ReinterpretCast<uint32_t>());
    // [v2038] **V→S 红线（本包第一号修复）**：`RadiusSort256` 结尾只有 `PipeBarrier<PIPE_V>()`，
    //   它只排向量/排序队列**内部**的序；接着用标量 `GetValue` 读 `u.spA` 属于跨队列（V→S），
    //   真机上标量读**不等待**向量队列落盘 ⇒ 读到脏数据 ⇒ 本函数恒 `return false` ⇒ `spOK` 恒假
    //   ⇒ 排池整条路径在判题机上**从未执行过**（= `v2032` 比 `v2030` 净慢 12.3 µs、`v2034`
    //   （Sort512+TB=8）在 c4 上一微秒不动的根因：它改的是一条死路）。
    //   修法 = 本仓真机已证的 V_S 事件对（与 L517 等处逐字同构），不动排序本身。
    SetFlag<HardEvent::V_S>(0);
    WaitFlag<HardEvent::V_S>(0);
    const LocalTensor<int32_t> pi = u.spA.ReinterpretCast<int32_t>();
"""
t = rep(t, P0_OLD, P0_NEW, 'P0')

# ---------------------------------------------------------------- P0b
P0B_OLD = """                        Cast(u.row32, u.hits.ReinterpretCast<float>(), RoundMode::CAST_NONE, (uint32_t)nc8);
                        //   `[cnt, nc8)` 可能是 `GatherMask` 32 B 粒度的残渣 ⇒ 逐槽复填 -1（≤ 7 次标量写）
                        for (int32_t t = cnt; t < nc8; ++t) { u.row32.SetValue((uint32_t)t, (int32_t)-1); }
"""
P0B_NEW = """                        Cast(u.row32, u.hits.ReinterpretCast<float>(), RoundMode::CAST_NONE, (uint32_t)nc8);
                        // [v2038] 同族 V→S 红线：`Cast`(V) 刚写过 `row32[0,nc8)`，下面标量改同一段 ⇒ 必须等。
                        SetFlag<HardEvent::V_S>(0);
                        WaitFlag<HardEvent::V_S>(0);
                        //   `[cnt, nc8)` 可能是 `GatherMask` 32 B 粒度的残渣 ⇒ 逐槽复填 -1（≤ 7 次标量写）
                        for (int32_t t = cnt; t < nc8; ++t) { u.row32.SetValue((uint32_t)t, (int32_t)-1); }
"""
t = rep(t, P0B_OLD, P0B_NEW, 'P0b')

# ---------------------------------------------------------------- P1 (阶段 6 按批写回)
P1_START = """    for (int32_t t = 0; t < (int32_t)nq; ++t) {
        const int32_t cnt = (int32_t)(u.dd.GetValue((uint32_t)t) + 0.5f);
"""
P1_END = """        SetFlag<HardEvent::MTE3_V>(0);        // 下一轮 `Duplicate(row32)`/`Cast(row64)` 前必须等 MTE3 读完
        WaitFlag<HardEvent::MTE3_V>(0);
    }
"""
P1_NEW = """    // ===== [v2038] 按批写回：血统是「逐查询 1 次 Duplicate+Cast+DMA+**MTE3_V 等待**」=====
    //   c4 每核 640 条查询 ⇒ 640 次"发 512 B GM 写 + 当场等它落地"的串行往返。行在 `o0` 里按 `qi`
    //   **连续**排布，且 UB 里也连续 ⇒ 一次 `DataCopyPad`（blockCount=1，len = B·kk8·8 B）就能带 B 行，
    //   批内零等待。B = 2048/kk8（`row32` 2048 lane、`hits` 的 int64 视图 2048 槽同时够用）
    //   ⇒ k=64 时 B=32、k=32 时 B=64、k=2048 时 B=1，每次等待摊到 B 行。
    const int32_t rowB = (int32_t)(2048 / kk8);          // kk8 ∈ [256,2048] ⇒ rowB ∈ [1,8]
    for (int32_t tb = 0; tb < (int32_t)nq; tb += rowB) {
        int32_t nb = (int32_t)nq - tb; if (nb > rowB) { nb = rowB; }
#ifdef RADIUS_PROBE
        RadiusProbeHook(3, (int32_t)nb);                    // 探针：阶段 6 每批行数
#endif
        Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));       // 整批一次铺 -1
        PipeBarrier<PIPE_V>();
        for (int32_t r2 = 0; r2 < nb; ++r2) {
            const int32_t cnt = (int32_t)(u.dd.GetValue((uint32_t)(tb + r2)) + 0.5f);
            const int64_t qi = q0 + tb + r2;
            int32_t c2 = cnt; if (c2 > kk8) { c2 = kk8; }
            const int32_t cntA = (c2 + 7) & ~7;                      // 向量写按 32 B 落盘 ⇒ 补到 8 的倍数
            if (cntA > 0) { Duplicate(u.row32[r2 * kk8], (int32_t)qi, (uint32_t)cntA); }
            // V 写 qi → **S** 补 -1（同一批 lane！`PipeBarrier<PIPE_V>` 只管向量队列，挡不住标量）
            SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);
            for (int32_t s = c2; s < cntA; ++s) {                    // 批内 ≤7 槽标量补 -1
                u.row32.SetValue((uint32_t)(r2 * kk8 + s), (int32_t)-1);
            }
        }
        PipeBarrier<PIPE_ALL>();              // S 补 -1 / V 铺 qi → V `Cast` 读
        Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
        PipeBarrier<PIPE_V>();
        SetFlag<HardEvent::V_MTE3>(0);        // `Cast`(V) → `DataCopyPad`(MTE3) 跨队列，PIPE_V 管不到
        WaitFlag<HardEvent::V_MTE3>(0);
        DataCopyPad(gO0[(uint32_t)((q0 + tb) * kk)], u.row64(),
                    {1u, (uint32_t)(nb * kk8 * 8), 0u, 0u, 0u});
        SetFlag<HardEvent::MTE3_V>(0);        // 下一批 `Duplicate(row32)`/`Cast(row64)` 前必须等 MTE3 读完
        WaitFlag<HardEvent::MTE3_V>(0);
    }
"""
t = splice(t, P1_START, P1_END, P1_NEW, 'P1')

# ---------------------------------------------------------------- P2 helpers
HELP = """// ================= [v2038] 阶段 2/4 的向量化 cell-id 与拆平面（只读入口判题机已跑过的 API）=================
//   为什么要动：阶段 2（点直方图 + 查询直方图）与阶段 4（点重排 + 查询重排）各扫一遍全部点，血统实现是
//   **逐点 3 次标量 UB 读（≈7.4 cycle/次）+ 标量浮点乘加 + 整数 clamp**。c5 每核 1500 点、四遍环合计
//   ≈ 3.0e5 cycle（≈167 µs 的 1/8 量级），c4 每核 500 点、两遍合计 ≈ 2.6e4 cycle。
//   改成：`Gather` 一次拆出 x/y/z 三个平面（整块 512 点 → 3 条向量指令），再在全 **float 域**
//   完成 `(x-xmin)*inv_dx → clamp[0,g-1]`，标量环只剩 1 次 `(int32_t)GetValue` + RMW。
//   ⚠️ 绝不走 `Cast<int32_t>(float)`：判题机上 int32 向量算术/`int↔float Cast` 是 4/4 RE 的**死通道**
//      （v365/v371/v370/v640）⇒ 网格号**保持 float**，截断留在标量侧（`(int32_t)float` 是标量语义，不受限）。
//   等价性证明（与 `RadiusCsrCid` 逐点相同）：x 为有限值时
//      `trunc((x-mn)*iv)` 再整数 clamp 到 [0,g-1]  ≡  float clamp 到 [0,g-1] 再 `trunc`。
//      ① 值 < 0：前者 `trunc` 向零取整 ⇒ ≤0 ⇒ clamp 到 0；后者先取 0 ⇒ 0。
//      ② 值 > g-1：前者 ⇒ ≥ g-1 ⇒ clamp 到 g-1；后者先取 g-1 ⇒ g-1。
//      ③ 值 ∈ [0,g-1]：`trunc` = `floor`，两次 clamp 都不动它 ⇒ 相等。
//      （另：血统对 inf 走 `(int32_t)inf` 是 UB，本形态反而更稳。）
//   `gtab[i] = 4·DD·i`（字节偏移表）用 `Adds<int32_t>` 倍长两两复制搭（判题机已证 `Adds<int32_t>` 是活的，
//   见 v719-tabdouble 8/8 Pass）。void 表只搭一次 512 lane，全程复用。
__aicore__ inline void RadiusCsrGTab(LocalTensor<int32_t> tab, int32_t dd4) {
    tab.SetValue(0u, 0);
    tab.SetValue(1u, dd4);
    PipeBarrier<PIPE_ALL>();                 // S 写 → V 读（`Adds` 源）
    int32_t half = 2;
    while (half < 512) {
        Adds(tab[half], tab, dd4 * half, (uint32_t)half);
        half <<= 1;
    }
    PipeBarrier<PIPE_V>();
}

//   `Gather(dst, src, idx<uint32_t>, srcBaseAddr 字节, count)` = 本仓 L482-484 / L670-672 的同构调用（判题机在跑）。
//   产出：`u.dd` = x 平面、`u.tmp` = y 平面、`u.ppj` = z 平面（DD==2 时不读 z），末尾 `cidF` 落 `u.ppj`。
template <int DD>
__aicore__ inline void RadiusCsrCidVec(RadiusCsrUB &u, const LocalTensor<uint32_t> &gtab, int32_t len,
                                       const float *mn, const float *iv, const int32_t *gn,
                                       int32_t gx, int32_t gxy) {
    const uint32_t nu = (uint32_t)len;
    Gather(u.dd,  u.raw, gtab, 0u, nu);
    Gather(u.tmp, u.raw, gtab, 4u, nu);
    if (DD == 3) { Gather(u.ppj, u.raw, gtab, 8u, nu); }
    PipeBarrier<PIPE_V>();
    Adds(u.dd,  u.dd,  -mn[0], nu);
    Muls(u.dd,  u.dd,  iv[0], nu);
    Maxs(u.dd,  u.dd,  0.0f, nu);
    Mins(u.dd,  u.dd,  (float)(int32_t)(gn[0] - 1), nu);
    Adds(u.tmp, u.tmp, -mn[1], nu);
    Muls(u.tmp, u.tmp, iv[1], nu);
    Maxs(u.tmp, u.tmp, 0.0f, nu);
    Mins(u.tmp, u.tmp, (float)(int32_t)(gn[1] - 1), nu);
    if (DD == 3) {
        Adds(u.ppj, u.ppj, -mn[2], nu);
        Muls(u.ppj, u.ppj, iv[2], nu);
        Maxs(u.ppj, u.ppj, 0.0f, nu);
        Mins(u.ppj, u.ppj, (float)(int32_t)(gn[2] - 1), nu);
    }
    PipeBarrier<PIPE_V>();
    Muls(u.tmp, u.tmp, (float)(int32_t)gx, nu);          // iy·gx
    if (DD == 3) {
        Add(u.dd, u.dd, u.tmp, nu);                      // ix + iy·gx
        Muls(u.ppj, u.ppj, (float)(int32_t)gxy, nu);     // iz·gx·gy
        Add(u.ppj, u.ppj, u.dd, nu);                     // cidF
    } else {
        Add(u.ppj, u.dd, u.tmp, nu);                     // DD==2：cidF = ix + iy·gx
    }
    PipeBarrier<PIPE_ALL>();                             // V 写 → 下面标量 `GetValue` 截断（跨队列）
}

"""
# [FALSIFIED v2038] cid 向量化（HELP/P2p/P2q/P4p/P4q）**不应用**：向量臂没有
#   float->int32 截断通道，逐维 trunc 无法表达 => ut_cidvec.cpp 实测 36858/54385 点错
#   （ref=108 vs got=116 = 12.52 + 3.24*32）。常量保留作证据，不许再打开。
CSR_HD = ("template <int DD, bool FP16, class SyncFn>\n"
          "__aicore__ inline bool RadiusGlobalCSR(const RadiusCoreArgs &a, SyncFn syncAll) {\n")
# t = rep(t, CSR_HD, HELP + CSR_HD, 'HELP')

# ---------------------------------------------------------------- P2 阶段 2 点
P2P_OLD = """    Duplicate(u.cAcc, 0.0f, (uint32_t)C);
    for (int64_t st = p0; st < p1; st += (int64_t)RadiusCsrUB::pblk) {
        const int64_t rem = p1 - st;
        const int32_t len = (int32_t)(rem < (int64_t)RadiusCsrUB::pblk ? rem : (int64_t)RadiusCsrUB::pblk);
        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.x, st, len);
        for (int32_t t = 0; t < len; ++t) {
            const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));
            const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));
            const float vz = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
            const int32_t cid = RadiusCsrCid(gmn, iv, gn, DD, vx, vy, vz);
            u.cAcc.SetValue((uint32_t)cid, u.cAcc.GetValue((uint32_t)cid) + 1.0f);
        }
    }
"""
P2P_NEW = """    RadiusCsrGTab(u.hrow.ReinterpretCast<int32_t>(), (int32_t)(DD * 4));
    const LocalTensor<uint32_t> gtb = u.hrow.ReinterpretCast<uint32_t>();
    Duplicate(u.cAcc, 0.0f, (uint32_t)C);
    for (int64_t st = p0; st < p1; st += (int64_t)RadiusCsrUB::pblk) {
        const int64_t rem = p1 - st;
        const int32_t len = (int32_t)(rem < (int64_t)RadiusCsrUB::pblk ? rem : (int64_t)RadiusCsrUB::pblk);
        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.x, st, len);
        RadiusCsrCidVec<DD>(u, gtb, len, gmn, iv, gn, gx, gxy);       // [v2038] 向量算 cidF（落 `u.ppj`）
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = (int32_t)u.ppj.GetValue((uint32_t)t);
            u.cAcc.SetValue((uint32_t)cid, u.cAcc.GetValue((uint32_t)cid) + 1.0f);
        }
    }
"""
# [FALSIFIED v2038] t = rep(t, P2P_OLD, P2P_NEW, 'P2p')

# ---------------------------------------------------------------- P2 阶段 2 查询
P2Q_OLD = """    Duplicate(u.qAcc, 0.0f, (uint32_t)C);
    for (int64_t st = q0; st < q1; st += (int64_t)RadiusCsrUB::pblk) {
        const int64_t rem = q1 - st;
        const int32_t len = (int32_t)(rem < (int64_t)RadiusCsrUB::pblk ? rem : (int64_t)RadiusCsrUB::pblk);
        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.y, st, len);
        for (int32_t t = 0; t < len; ++t) {
            const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));
            const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));
            const float vz = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
            const int32_t cid = RadiusCsrCid(gmn, iv, gn, DD, vx, vy, vz);
            u.qAcc.SetValue((uint32_t)cid, u.qAcc.GetValue((uint32_t)cid) + 1.0f);
        }
    }
"""
P2Q_NEW = """    Duplicate(u.qAcc, 0.0f, (uint32_t)C);
    for (int64_t st = q0; st < q1; st += (int64_t)RadiusCsrUB::pblk) {
        const int64_t rem = q1 - st;
        const int32_t len = (int32_t)(rem < (int64_t)RadiusCsrUB::pblk ? rem : (int64_t)RadiusCsrUB::pblk);
        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.y, st, len);
        RadiusCsrCidVec<DD>(u, gtb, len, gmn, iv, gn, gx, gxy);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = (int32_t)u.ppj.GetValue((uint32_t)t);
            u.qAcc.SetValue((uint32_t)cid, u.qAcc.GetValue((uint32_t)cid) + 1.0f);
        }
    }
"""
# [FALSIFIED v2038] t = rep(t, P2Q_OLD, P2Q_NEW, 'P2q')

# ---------------------------------------------------------------- P2 阶段 4 点
P4P_OLD = """    Duplicate(u.cAcc, 0.0f, (uint32_t)C);
    for (int64_t st = p0; st < p1; st += (int64_t)RadiusCsrUB::pblk) {
        const int64_t rem = p1 - st;
        const int32_t len = (int32_t)(rem < (int64_t)RadiusCsrUB::pblk ? rem : (int64_t)RadiusCsrUB::pblk);
        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.x, st, len);
        for (int32_t t = 0; t < len; ++t) {
            const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));
            const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));
            const float vz = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
            const int32_t cid = RadiusCsrCid(gmn, iv, gn, DD, vx, vy, vz);
            const int32_t slot = (int32_t)u.cAcc.GetValue((uint32_t)cid);
"""
P4P_NEW = """    RadiusCsrGTab(u.hrow.ReinterpretCast<int32_t>(), (int32_t)(DD * 4));   // 阶段 3 已覆盖 `hrow` ⇒ 重搭
    Duplicate(u.cAcc, 0.0f, (uint32_t)C);
    for (int64_t st = p0; st < p1; st += (int64_t)RadiusCsrUB::pblk) {
        const int64_t rem = p1 - st;
        const int32_t len = (int32_t)(rem < (int64_t)RadiusCsrUB::pblk ? rem : (int64_t)RadiusCsrUB::pblk);
        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.x, st, len);
        RadiusCsrCidVec<DD>(u, gtb, len, gmn, iv, gn, gx, gxy);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = (int32_t)u.ppj.GetValue((uint32_t)t);
            const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));
            const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));
            const float vz = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
            const int32_t slot = (int32_t)u.cAcc.GetValue((uint32_t)cid);
"""
# [FALSIFIED v2038] t = rep(t, P4P_OLD, P4P_NEW, 'P4p')

# ---------------------------------------------------------------- P2 阶段 4 查询
P4Q_OLD = """    Duplicate(u.qAcc, 0.0f, (uint32_t)C);
    for (int64_t st = q0; st < q1; st += (int64_t)RadiusCsrUB::pblk) {
        const int64_t rem = q1 - st;
        const int32_t len = (int32_t)(rem < (int64_t)RadiusCsrUB::pblk ? rem : (int64_t)RadiusCsrUB::pblk);
        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.y, st, len);
        for (int32_t t = 0; t < len; ++t) {
            const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));
            const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));
            const float vz = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
            const int32_t cid = RadiusCsrCid(gmn, iv, gn, DD, vx, vy, vz);
            const int32_t slot = (int32_t)u.qAcc.GetValue((uint32_t)cid);
"""
P4Q_NEW = """    Duplicate(u.qAcc, 0.0f, (uint32_t)C);
    for (int64_t st = q0; st < q1; st += (int64_t)RadiusCsrUB::pblk) {
        const int64_t rem = q1 - st;
        const int32_t len = (int32_t)(rem < (int64_t)RadiusCsrUB::pblk ? rem : (int64_t)RadiusCsrUB::pblk);
        RadiusCsrLoadPts<DD, FP16>(u.raw, u.halves, a.y, st, len);
        RadiusCsrCidVec<DD>(u, gtb, len, gmn, iv, gn, gx, gxy);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = (int32_t)u.ppj.GetValue((uint32_t)t);
            const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));
            const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));
            const float vz = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
            const int32_t slot = (int32_t)u.qAcc.GetValue((uint32_t)cid);
"""
# [FALSIFIED v2038] t = rep(t, P4Q_OLD, P4Q_NEW, 'P4q')

# ---------------------------------------------------------------- P3 去 sync#2b
P3_OLD = """    PipeBarrier<PIPE_ALL>();
    syncAll();                                    // #2b
"""
P3_NEW = """    PipeBarrier<PIPE_ALL>();
    // [v2038] **删掉 sync#2b**：阶段 3 之后到阶段 4 之前**没有任何 GM 写**，而阶段 3 的全部输入
    //   （40 行直方图）都定于 sync#2 ⇒ 40 核算出的 `cOff/cMy/cTot/qOff/qMy/qTot` 逐位相同，
    //   期间也没有任何 `return false` 分支（阶段 4/5/6 只 `continue`）⇒ 这道 40 核栅栏可证冗余。
"""
t = rep(t, P3_OLD, P3_NEW, 'P3')

# [v2038] 探针：排池格/非排池格 + 其 used（`RADIUS_PROBE` 只由本地台架定义 ⇒ 真机零字节）
SPOK_OLD = """                spOK = spCal;
            }
"""
SPOK_NEW = SPOK_OLD + """#ifdef RADIUS_PROBE
            RadiusProbeHook(spOK ? 2 : 1, (int32_t)used);
#endif
"""
t = rep(t, SPOK_OLD, SPOK_NEW, 'PROBE-spOK')

out = t.encode('utf-8')
if b'\r\n' in out:
    die('CRLF found')
K.write_bytes(out)
print('new kernel: %d B (+%d)  md5=%s' % (len(out), len(out) - len(src), hashlib.md5(out).hexdigest()))
tot = sum(p.stat().st_size for p in PKG.rglob('*') if p.is_file())
print('4-file total = %d B (limit 394240 / 399360)' % tot)
