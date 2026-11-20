# -*- coding: utf-8 -*-
"""把 v336 的 fp32 !seg 臂换成「CompareScalar + GatherMask」版（官方一手模板）。

用法: python -B build/research/norecheck/mk_gmask.py [--check]
  --check 只报告当前文件是否已是新臂（不写文件）。
"""
import hashlib
import io
import sys

SRC = r'ops/radius/v336-norecheck/op_kernel/radius.cpp'
MARK_OLD = '// ================= [v336] 零标量复核的 fp32 !seg 向量扫描 ================='
MARK_OLD2 = '// ================= [v336] GatherMask 臂：fp32 · !seg · 零标量复核 ================='
MARK_NEXT = '// ===== [v328] fp16 版向量门控扫描 ====='
MARK_DISP_OLD_START = '        if (RadiusVecNoRecheck<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
MARK_DISP_NEW_START = '        if (RadiusVecMaskScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'

DISPATCH_BLOCK = '''        // [v336] 先试"零标量复核"臂（官方 GatherMask 路线，一手模板见函数头）：
        //   判据 `d2 <= r2` 在向量域**精确**成立（与标量 RadiusDist2 同一运算次序 ⇒ 逐位同值）
        //   ⇒ 一次标量复核都不做，只把掩码压缩出的下标逐个写出去（每查询 ≤ K 次 GetValue）。
        //   两个"只在真机上可知"的语义（掩码位序、GatherMask 长度截断）由进臂探针实测；
        //   A 方案（strided DataCopyPad 拆平面，blockLen=4 B）的搬运语义也现场比对 GM 真值。
        //   任一测不出来 ⇒ return false ⇒ 本分支原样退回 v328 的 OR 门（8/8 Pass 的那条路径）。
        if (RadiusVecMaskScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
        RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);
        return;
'''

ARM = r'''// ================= [v336] GatherMask 臂：fp32 · !seg · 零标量复核 =================
// 一手模板 = build/refhunt/_driving/kernels__op_kernel__radius.cpp（Ascend/DrivingSDK PR #1204）
//   L141–169；共享规格 build/research/gathermask/SPEC.md。逐条映射：
//   [g1] L144-150  Subs/Adds ×DD + Mul ×DD + Add ×(DD-1) 算 d2
//         —— 本文件的 `Adds(.., -y)` / `Mul` / `Add(d2,d2,tt)` 与标量 `RadiusDist2` 的
//            `a0 = p[0]-y0; d2 = a0*a0 + a1*a1; d2 = d2 + a2*a2` **运算次序逐字对应**
//            ⇒ d2 的 fp32 位型与标量路径逐位相同，这是"零复核"能成立的地基；
//   [g2] L152       `CompareScalar(maskU8, d2, r2, CMPMODE::LE, al)` ⇒ 1 bit/元素、位压缩；
//   [g3] L15/152 注释 `ALIGN_NUM_64 = 64; // CompareScalar requires 256B alignment`
//         ⇒ 一切 calCount 取 al = ceil64(valid)（尾块也只算到 64 对齐）；
//   [g4] L157       `GatherMask(sel, ix, maskU32, true, valid, {1,1,0,0}, selectCnt)`
//         —— 第 5 参用**精确** valid（官方分工：掩码照 64 对齐算、消费只认精确长度），
//            第 7 参是输出 `selectCnt`；不 in-place（pinv_compact.h:177+183 是异址形态）；
//   [g5] L159       `PipeBarrier<PIPE_ALL>()` 之后才读 `selectCnt`（出参是标量，V→S 必须显式排）；
//   [g6] L156       `CreateVecIndex` 造"下标"源向量 —— 本臂在**进臂时造一次**：块内的下标是
//            局部量（0..CH-1）或常量字节偏移（e*DD*4），与块号无关 ⇒ 不需要每块重造；
//   [g7] L160-163   截断到上限（本文件的上限 = K − 该查询已写槽数）；
//   [g8] L164-167   写出去（本文件用 `RadiusPut` 逐槽写 int64 两行，不用 DataCopyPad 整行搬）。
//
// 与 v328（门 + 复核）和 v336-reduce（指示向量 + WholeReduceSum/Max）的**本质区别**：
//   v328  = 宽容阈 `r2s = r2*1.01` 做**超集**门，开块内 64 点全标量复核 ⇒ 每点复核量 ≈ f = 0.25；
//   v336-reduce = 指示向量 + WholeReduceSum 计数 + WholeReduceMax 定唯一位置 ⇒ 每点复核 f/64，
//           但仍要复核，且依赖三个只有真机可知的 reduce 语义（形态/步长/索引编码）；
//   v336-gmask = 布尔掩码 = **精确集合** ⇒ 复核量 = 0，产出的是"命中点的全局下标"（不是门），
//           标量只做 ≤ K 次 `GetValue` + 装槽 ⇒ 与"点数"彻底解耦（这就是 c4 的病根）。
//
// 三条语义硬约束在本函数里的落点（SPEC §3）：
//   ① "按扫描序取前 K"：!seg ⇒ 扫描序 = [0,n) 升序 ⇒ 块升序（尾块最后）、块内 GatherMask
//      保序压缩（升序）、每块只取前 min(selectCnt, K−已写) 个 ⇒ 与标量 j=0..n-1 的装槽次序
//      逐槽一致（v327 的教训：次序反了 ⇒ 用例 1/4/6 必 WA）；
//   ② ignore_same_index ⇒ 在掩码上清掉第 (i−base) 位（<4 条标量 RMW），再 `PipeBarrier<PIPE_V>`
//      —— 位序由进臂探针实测（`gLsb`），LSB-first 与反向两种都能正确清；
//   ③ out 是 int64 两行（row0/row1）⇒ 向量只产出 int32 下标，标量循环 ≤ K ≤ 128 次。
//
// 平面布局（`NRC_GM_PLANE=1`，**默认**）：x 是 [n][DD] 交错，用 **strided DataCopyPad** 一次拆一个
//   坐标平面：blockCount = valid 点、blockLen = 4 B、GM 侧 srcStride = (DD−1)*4 B、UB 侧 dstStride=0
//   ⇒ 平面稠密、**不需要 Gather**、也**不需要 stride-8 填充**（SPEC §5-A）。
//   ⚠ `blockLen = 4` 这一点**没有一手证据**（`pinv_dsl_common.h:21` 的 `cols` 最小是 8）⇒ 见 NOTES §7
//     R1 与下面的 [v336-gmask-dmaprobe]：进臂先搬 8 个点、逐点比对 GM 真值，不符 ⇒ return false
//     ⇒ 调用方走 v328 的 OR 门（**不会写坏一个字节**；语义错能被本地/真机同一段代码拦住）。
// 平面布局（`NRC_GM_PLANE=0`，编译期兜底）：沿用 v328 的"整块搬 + Gather 解交错"（第 140 炮真机
//   8/8 过的形态），主循环同样换成掩码压缩。两种模式只差"平面怎么来"和"索引表种子怎么造"，
//   落写与截断逻辑是**同一份代码** ⇒ 开关只影响搬运，不影响语义。
//
// UB 预算（196608 B）：
//   A：CH*(4*DD + 12) + LV_MK ⇒ DD=2 9216 → 185504 B (94.4%)；DD=3 7680 → 185312 B (94.3%)
//   B：CH*(8*DD + 12) + LV_MK ⇒ DD=2 6656 → 187232 B (95.2%)；DD=3 5248 → 189616 B (96.5%)
//   （LV_MK = ceil32(CH/8 + 32) 是位压缩掩码，留 32 B 余量）
#ifndef NRC_GM_PLANE
#define NRC_GM_PLANE 1
#endif

template <int DD>
struct NrcCfg {
#if NRC_GM_PLANE
    enum { CH = (DD == 3) ? 7680 : 9216 };
#else
    enum { CH = (DD == 3) ? 5248 : 6656 };
#endif
    enum { QB = 16 };                        // 一批查询（共享一次平面搬运）
};

template <int DD>
__aicore__ inline bool RadiusVecMaskScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    const int64_t n      = a.n;
    const int64_t kk     = a.k;
    const bool    canScan = (a.r > 0.0f) || (a.r2 > 0.0f);   // r=0 ⇒ 整段 (-1,-1)（契约）
    const int64_t CH     = (int64_t)NrcCfg<DD>::CH;
    const int64_t QB     = (int64_t)NrcCfg<DD>::QB;
    // 索引表一项代表多少个 float 元素：A 模式是局部下标（1），B 模式是字节偏移 /4 的倍率
    const int64_t UNIT   = (NRC_GM_PLANE ? 1 : (int64_t)(DD * 4));

    // ---- UB 静态布局（32 B 对齐）----
    //   mk  = 位压缩掩码（CH 位 ⇒ CH/8 B，+32 B 余量，只有 ≥32 B 对齐才安全）
    //   pl  = DD 条坐标平面（A：strided DMA 落在这里；B：Gather 落在这里）
    //   d2  = 距离平方；tt = 临时（向量侧），**块内被 sel 别名复用**（GatherMask 的落点）
    //   ix  = 索引/偏移表（进臂造一次，块间不变；GatherMask 只读它）
    //   raw = 仅 B 模式：整块交错搬入的源（Gather 的 src）
    const int64_t  LV_MK  = ((CH / 8) + 32 + 31) / 32 * 32;
    const uint32_t oMK    = 0u;
    const uint32_t oPL    = (uint32_t)LV_MK;
    const uint32_t oD2    = oPL + (uint32_t)(CH * DD * 4);
    const uint32_t oTT    = oD2 + (uint32_t)(CH * 4);
    const uint32_t oIX    = oTT + (uint32_t)(CH * 4);
    const uint32_t oRAW   = oIX + (uint32_t)(CH * 4);
    const uint32_t LV_RAW = (NRC_GM_PLANE ? 0u : (uint32_t)(CH * DD * 4));

    LocalTensor<uint8_t>  mk8 (TPosition::VECCALC, oMK,  (uint32_t)LV_MK);
    LocalTensor<uint32_t> mk32(TPosition::VECCALC, oMK,  (uint32_t)(LV_MK / 4));
    LocalTensor<float>    c0  (TPosition::VECCALC, oPL,  (uint32_t)CH);
    LocalTensor<float>    c1  (TPosition::VECCALC, oPL + (uint32_t)(CH * 4), (uint32_t)CH);
    LocalTensor<float>    c2  (TPosition::VECCALC, oPL + (uint32_t)(CH * 8),
                               (uint32_t)((DD == 3) ? CH : 0));
    LocalTensor<float>    d2  (TPosition::VECCALC, oD2,  (uint32_t)CH);
    LocalTensor<float>    tt  (TPosition::VECCALC, oTT,  (uint32_t)CH);
    LocalTensor<uint32_t> ix  (TPosition::VECCALC, oIX,  (uint32_t)CH);
    LocalTensor<uint32_t> sel (TPosition::VECCALC, oTT,  (uint32_t)CH);   // 别名 tt
    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, LV_RAW);         // A 模式尺寸 0

    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);
    GlobalTensor<float> gx;
    gx.SetGlobalBuffer(xgp);

    // ---- 索引/偏移表（进臂一次；块间、查询间都不变）----
#if NRC_GM_PLANE
    // 局部下标 0..CH-1（官方 L156 的 CreateVecIndex 形态，一次调用替代 CH 次 SetValue）
    CreateVecIndex(ix, (uint32_t)0u, (uint32_t)CH);
#else
    // 字节偏移表 e*DD*4（v328 就在用的形态：`Gather` 的 srcOffset/srcBaseAddr 都是字节域，
    //   refs/others/code/op_kernel/linalg_pinv.cpp:63/67 与 pinv_pipeline.h:339 三处互证）
    for (int64_t e = 0; e < CH; ++e) { ix.SetValue((uint32_t)e, (uint32_t)(e * (int64_t)(DD * 4))); }
#endif
    PipeBarrier<PIPE_ALL>();

    // ---- [v336-gmask-probe] 掩码消费语义自校准（每核每组一次，约 20 条标量指令）----
    //   手工造掩码字（**绕开 CompareScalar**），只考"GatherMask 怎么读位"这一件事：
    //     字0 = 0x5（bit0、bit2）、字1 = 0 ⇒ 若 bit0 ↔ 元素 0 ⇒ 压缩出 (0,2)；反向 ⇒ (29,31)。
    //   ⇒ 两支都能正确清位（`gLsb` 决定 31−(i&31) 还是 i&31），**其它任何指纹一律整臂放弃**。
    //   第二测：再把 bit32 置上、第 5 参只给 32 ⇒ `selectCnt` 必须是 2（默认分工成立），
    //   若变成 3 ⇒ "算到 al、只消费 valid" 这条分工不成立（尾块就会多吃点）⇒ 放弃。
    bool gLsb = true;
    {
        LocalTensor<uint32_t> pv(TPosition::VECCALC, oD2, (uint32_t)(CH / 4));  // 探针落点（复用 d2 区）
        uint64_t probeCnt = 0;
        mk32.SetValue(0u, 0x5u);
        mk32.SetValue(1u, 0u);
        PipeBarrier<PIPE_ALL>();
        GatherMask(pv, ix, mk32, true, (uint32_t)64u, {1, 1, 0, 0}, probeCnt);
        PipeBarrier<PIPE_ALL>();
        const int64_t v0 = (int64_t)pv.GetValue(0u);
        const int64_t v1 = (int64_t)pv.GetValue(1u);
        if (probeCnt == 2u && v0 == 0 && v1 == 2 * UNIT) {
            gLsb = true;                                   // LSB-first（本仓一手对应的约定）
        } else if (probeCnt == 2u && v0 == 29 * UNIT && v1 == 31 * UNIT) {
            gLsb = false;                                  // 32 位字内反向
        } else if (probeCnt == 2u && v0 == 61 * UNIT && v1 == 63 * UNIT) {
            gLsb = false;                                  // 64 元素组内反向
        } else {
            return false;
        }
        mk32.SetValue(0u, 0x5u);
        mk32.SetValue(1u, 0x1u);                           // 再置 bit32（元素 32 或 33，反序也超界）
        PipeBarrier<PIPE_ALL>();
        GatherMask(pv, ix, mk32, true, (uint32_t)32u, {1, 1, 0, 0}, probeCnt);
        PipeBarrier<PIPE_ALL>();
        if (probeCnt != 2u) { return false; }
        mk32.SetValue(0u, 0u);
        mk32.SetValue(1u, 0u);
        PipeBarrier<PIPE_ALL>();
    }

#if NRC_GM_PLANE
    // ---- [v336-gmask-dmaprobe] A 方案的搬运语义现场自检（NOTES §7 R1）----
    //   搬 8 个点（DD=2/3 同一段代码），逐点比对"第 0 坐标"的 GM 真值：
    //     命中 ⇒ blockLen 按字节、srcStride 按"间隙字节"解释都对；不符（或搬空了）⇒ return false。
    //   语义错在这里一定被抓住（不是靠人算），代价 ≈ 1 次 8 点 DMA + 3 次 GetValue。
    {
        DataCopyExtParams cpP { (uint16_t)8u, 4u, (uint32_t)((DD - 1) * 4), 0u, 0u };
        DataCopyPadExtParams<float> padP { false, 0, 0, 0.0f };
        DataCopyPad(c0, gx[0u], cpP, padP);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        PipeBarrier<PIPE_ALL>();
        const int64_t chk[3] = { 1, 2, 7 };
        for (int64_t t = 0; t < 3; ++t) {
            const int64_t e = chk[t];
            if (c0.GetValue((uint32_t)e) != xgp[e * DD]) { return false; }
        }
        PipeBarrier<PIPE_ALL>();
    }
#endif

    for (int64_t bq = qs0; bq < qs1; bq += QB) {
        const int64_t nq = ((qs1 - bq) < QB) ? (qs1 - bq) : QB;
        int64_t cnt[16];
        float   y0[16], y1[16], y2[16];
        bool    full[16];
        int64_t remain = 0;
        for (int64_t q = 0; q < nq; ++q) {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (bq + q) * DD;
            y0[q] = yf[0];
            y1[q] = yf[1];
            y2[q] = (DD == 3) ? yf[2] : 0.0f;
            cnt[q] = 0;
            full[q] = !canScan;                      // r <= 0 ⇒ 该查询整段留空
            if (!full[q]) { ++remain; }
        }
        const int64_t fullEnd = (n / CH) * CH;
        const bool    hasTail = (fullEnd < n);
        const int64_t nIter   = fullEnd / CH + (hasTail ? 1 : 0);
        for (int64_t it = 0; it < nIter && remain > 0; ++it) {
            // 块序**必须升序**（尾块最后）—— 与 v327-fix 同一条教训。
            const int64_t base  = it * CH;
            const int64_t valid = ((n - base) < CH) ? (n - base) : CH;
            const int64_t al    = ((valid + 63) / 64) * 64;   // CompareScalar 的 256 B 对齐口径

#if NRC_GM_PLANE
            // ---- A：strided DMA 拆平面（每坐标平面一条；blockCount = valid ≤ CH ≤ 65535）----
            DataCopyExtParams cpPlane { (uint16_t)valid, 4u, (uint32_t)((DD - 1) * 4), 0u, 0u };
            DataCopyPadExtParams<float> padPlane { false, 0, 0, 0.0f };
            DataCopyPad(c0, gx[(uint32_t)(base * DD) + 0u], cpPlane, padPlane);
            DataCopyPad(c1, gx[(uint32_t)(base * DD) + 1u], cpPlane, padPlane);
            if (DD == 3) { DataCopyPad(c2, gx[(uint32_t)(base * DD) + 2u], cpPlane, padPlane); }
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            PipeBarrier<PIPE_V>();
#else
            // ---- B：整块交错搬入 + Gather 解交错（与 v328 逐字节相同的搬运形态）----
            const uint32_t nf  = (uint32_t)(valid * DD);
            const uint32_t nf8 = (nf + 7u) & ~7u;    // DataCopy 的 calCount 静默取整到 32 B
            DataCopy(raw, gx[(uint32_t)(base * DD)], nf8);
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            PipeBarrier<PIPE_V>();
            Gather(c0, raw, ix, 0u, (uint32_t)valid);
            Gather(c1, raw, ix, 4u, (uint32_t)valid);
            if (DD == 3) { Gather(c2, raw, ix, 8u, (uint32_t)valid); }
            PipeBarrier<PIPE_V>();
#endif
            for (int64_t q = 0; q < nq; ++q) {
                if (full[q]) { continue; }
                // 上一轮标量读（掩码位、压缩下标）→ 本轮向量写：S→V 显式排一次
                SetFlag<HardEvent::S_V>(0);
                WaitFlag<HardEvent::S_V>(0);
                // ---- [g1] d2（次序 = RadiusDist2：a0*a0 + a1*a1 先，DD=3 再 + a2*a2）----
                Adds(d2, c0, -y0[q], (uint32_t)al);
                Mul(d2, d2, d2, (uint32_t)al);
                Adds(tt, c1, -y1[q], (uint32_t)al);
                Mul(tt, tt, tt, (uint32_t)al);
                Add(d2, d2, tt, (uint32_t)al);
                if (DD == 3) {
                    Adds(tt, c2, -y2[q], (uint32_t)al);
                    Mul(tt, tt, tt, (uint32_t)al);
                    Add(d2, d2, tt, (uint32_t)al);
                }
                PipeBarrier<PIPE_V>();
                // ---- [g2][g3] 精确判据 + 64 元素对齐 ----
                CompareScalar(mk8, d2, a.r2, CMPMODE::LE, (uint32_t)al);
                // ---- ② ignore_same_index：清掉本块里 j == i 的那一位（<4 条 RMW）----
                if (a.ignSame) {
                    const int64_t lx = (bq + q) - base;
                    if (lx >= 0 && lx < valid) {
                        SetFlag<HardEvent::V_S>(0);
                        WaitFlag<HardEvent::V_S>(0);
                        const uint32_t w = (uint32_t)(lx >> 5);
                        const uint32_t m = mk32.GetValue(w);
                        const uint32_t bit = (uint32_t)(gLsb ? (lx & 31) : (31 - (lx & 31)));
                        mk32.SetValue(w, m & ~(1u << bit));
                        SetFlag<HardEvent::S_V>(0);
                        WaitFlag<HardEvent::S_V>(0);
                        PipeBarrier<PIPE_V>();
                    }
                }
                // ---- [g4][g5] 压缩 + 精确 selectCnt ----
                PipeBarrier<PIPE_V>();
                uint64_t selCnt = 0;
                GatherMask(sel, ix, mk32, true, (uint32_t)valid, {1, 1, 0, 0}, selCnt);
                PipeBarrier<PIPE_ALL>();          // 出参是标量 ⇒ 必须排到 V 之后
                // ---- [g7] 截断 + [g8] 落写：标量只跑 min(selectCnt, 剩余槽) ≤ K 次 ----
                int64_t take = (int64_t)selCnt;
                const int64_t room = kk - cnt[q];
                if (take > room) { take = room; }
                for (int64_t t = 0; t < take; ++t) {
                    const int64_t v = (int64_t)sel.GetValue((uint32_t)t);
                    const int64_t g = base + (NRC_GM_PLANE ? v : (v / (int64_t)(DD * 4)));
                    RadiusPut(a.o0, a.o1, (bq + q) * kk + cnt[q], (bq + q), g, a0, b0, a1, b1);
                    ++cnt[q];
                }
                if (cnt[q] == kk) { full[q] = true; --remain; }
            }
            // WAR：下一次搬运覆盖平面之前，向量侧对本块平面的读者必须全部结束
            SetFlag<HardEvent::V_MTE2>(1);
            WaitFlag<HardEvent::V_MTE2>(1);
        }
        // 未填满的槽位写 (-1,-1)：只在 [cnt, k) 上写，与标量路径逐槽等价
        for (int64_t q = 0; q < nq; ++q) {
            const int64_t slot = (bq + q) * kk;
            for (int64_t c = cnt[q]; c < kk; ++c) {
                RadiusPut(a.o0, a.o1, slot + c, -1, -1, a0, b0, a1, b1);
            }
        }
    }
    return true;
}

'''


def main():
    raw = io.open(SRC, 'rb').read()
    txt = raw.decode('utf-8')
    check = '--check' in sys.argv
    if MARK_OLD2 in txt and MARK_DISP_NEW_START in txt:
        print('ALREADY_NEW  bytes=%d crlf=%d' % (len(raw), raw.count(b'\r\n')))
        return
    if MARK_OLD not in txt:
        raise SystemExit('FAIL: old marker not found')
    if text_count(txt, MARK_NEXT) != 1:
        raise SystemExit('FAIL: next marker count %d' % text_count(txt, MARK_NEXT))
    if text_count(txt, MARK_DISP_OLD_START) != 1:
        raise SystemExit('FAIL: dispatch line count %d' % text_count(txt, MARK_DISP_OLD_START))
    if check:
        print('WOULD_REPLACE ok')
        return
    i = txt.index(MARK_OLD)
    j = txt.index(MARK_NEXT)
    new = txt[:i] + ARM.replace('\r\n', '\n') + txt[j:]
    # 派发行：改调新臂，并把上面那段 [v336] 注释块一起换掉
    k0 = new.index('        // [v336] 先试"零标量复核"臂：块宽从 1024 抬到 8192')
    k1 = new.index(MARK_DISP_OLD_START) + len(MARK_DISP_OLD_START) + 1
    tail = new[k1:]
    # tail 开头是 "        RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);\n        return;\n    }"
    new = new[:k0] + DISPATCH_BLOCK.replace('\r\n', '\n') + tail
    out = new.encode('utf-8')
    if b'\r\n' in out:
        out = out.replace(b'\r\n', b'\n')
    io.open(SRC, 'wb').write(out)
    b = io.open(SRC, 'rb').read()
    print('WROTE bytes=%d crlf=%d md5=%s'
          % (len(b), b.count(b'\r\n'), hashlib.md5(b).hexdigest().upper()))


def text_count(s, sub):
    return s.count(sub)


main()
