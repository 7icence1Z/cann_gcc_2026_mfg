# -*- coding: utf-8 -*-
"""S2 (跨 cell 共用一次解交错) 生成器。

v1012-cellcmpt2 = v940-c2vec + S2          (S2 单独；S1 的压实段保持 v940 原样)
v1013-cellcmpt3 = v1010-cellcmpt1 + S2     (S1 + S2 合成)

只做行区间拼接，不重排任何别的代码。输出统一 LF。
"""
import io, hashlib, os, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OPS = os.path.join(ROOT, 'ops', 'radius')
SRC = os.path.join(OPS, 'v1010-cellcmpt1')

# ---------------------------------------------------------------- 区间（1-based，含）
R1 = (1422, 1456)   # struct RadiusCellUB + 两条 static_assert
R2 = (1487, 1524)   # RadiusCellRows（y 侧逐 cell 扫）
R3 = (1526, 1615)   # RadiusCellExact
R4 = (1617, 1716)   # RadiusCellGroup
R5 = (1769, 1796)   # RadiusQueryCells 尾：stride/serial 建立 + 格循环

STRUCT = r'''
// ===== [S2] 解交错跨 cell 共享 —— UB 布局 =====
//   一个核的 nc 个 cell 扫的是**同一份查询点集**（`a.y`），而解交错只依赖 slab、不依赖 cell
//   ⇒ 把 y 侧循环倒过来（slab 外层、cell 内层）：每核解交错 lane 数 /nc（80 → 20 次 Gather，
//   −122 880 permute lane）。代价：nc 个 cell 的候选/查询状态必须**同时驻留** ⇒
//   `packed`/`ys`/`counts`/`rows` 按 cell 分区。
//   偏移表（字节，全部 32 B 对齐；末端 184 832 B ≤ 192 512 B，见 NOTES 的逐项账）：
//     0 stride 4 KiB | 4096 serial 4 KiB | 8192+4096d plane0..2 12 KiB |
//     20480 packed 4cell×4面×5376 B = 84 096 | 106496 dist 5376 | 111872 term 5376 |
//     117248 work 5376（hits 同址，与原版同样的死区复用） | 106496 raw 12 288（load-only） |
//     122624 halves 6144 | 128768 mask 256 | 129024 cut 6×256 | 130560 rows 4×4096 = 16 384 |
//     146944 ys 4×6144 = 24 576 | 171520 counts 4×2048 = 8 192 |
//     179712 i32 | 180736 o0row | 182784 o1row
struct RadiusCellUB {
    __aicore__ inline RadiusCellUB() {}
    static constexpr int slab     = 512;   // [S2] y 侧解交错块（原 2048；= 每 cell 每次追加的上界）
    static constexpr int xslab    = 1024;  // 点集扫描块（原 slab）
    static constexpr int nc       = 4;     // 一个核同时驻留的 cell 数
    static constexpr int packet   = 256;   // 每 cell 候选缓冲的刷新阈值
    static constexpr int capacity = packet + xslab + 64;   // 1 344 = 刷新上界 + 追加上界
    static constexpr int rowsPer  = 2048;  // 每 cell 查询行上限（超了 fail-closed）
    static constexpr int yslot    = 3*512; // 每 cell 的 ys 槽数（下标 d*512+q）
    LocalTensor<uint32_t> stride{TPosition::VECCALC, 0, xslab};
    LocalTensor<float> serial{TPosition::VECCALC, 4096, xslab};
    __aicore__ inline LocalTensor<float> plane(int d) {
        return LocalTensor<float>(TPosition::VECCALC, 8192+4096*d, xslab);
    }
    __aicore__ inline LocalTensor<float> packed(int c, int d) {
        return LocalTensor<float>(TPosition::VECCALC, 20480+(4*c+d)*(capacity*4), capacity);
    }
    // Load ends before arithmetic. The gathered IDs can reuse work after the compare.
    LocalTensor<float> raw{TPosition::VECCALC, 106496, 3*xslab};
    LocalTensor<float> dist{TPosition::VECCALC, 106496, capacity};
    LocalTensor<float> term{TPosition::VECCALC, 111872, capacity};
    LocalTensor<float> work{TPosition::VECCALC, 117248, capacity};
    LocalTensor<int32_t> hits{TPosition::VECCALC, 117248, capacity};
    LocalTensor<half> halves{TPosition::VECCALC, 122624, 3*xslab};
    LocalTensor<uint8_t> mask{TPosition::VECCALC, 128768, 256};
    __aicore__ inline LocalTensor<uint8_t> cut(int t) {
        return LocalTensor<uint8_t>(TPosition::VECCALC, 129024+256*t, 256);
    }
    __aicore__ inline LocalTensor<uint16_t> rowsOf(int c) {
        return LocalTensor<uint16_t>(TPosition::VECCALC, 130560+2*rowsPer*c, rowsPer);
    }
    __aicore__ inline LocalTensor<float> ysOf(int c) {
        return LocalTensor<float>(TPosition::VECCALC, 146944+4*yslot*c, yslot);
    }
    __aicore__ inline LocalTensor<int32_t> countsOf(int c) {
        return LocalTensor<int32_t>(TPosition::VECCALC, 171520+2048*c, 512);
    }
    // [v809] 整行写回缓冲：S2 把 plane 缩到 4 KiB、plane(0) 的死区没了 ⇒ 独立分配。
    LocalTensor<int32_t> i32{TPosition::VECCALC, 179712, 256};
    LocalTensor<int64_t> o0row{TPosition::VECCALC, 180736, 256};
    LocalTensor<int64_t> o1row{TPosition::VECCALC, 182784, 256};
};
static_assert(184832 <= 192512, "S2 query-cell UB end");
static_assert(RadiusCellUB::capacity % 64 == 0, "capacity must be a 64-lane multiple");
static_assert(RadiusCellUB::capacity >= RadiusCellUB::packet + RadiusCellUB::xslab + 8, "append bound");
'''

SCAN = r'''
// [S2] y 侧：一个 slab 只 Load+解交错一次，`ncell` 个 cell 共用；rows 按 cell 分区记录
//   （每 cell 一张**按 slab 升序**的行表，与旧版逐 cell 全量重扫得到的表逐项相同）。
//   `sizes[c] > u.rowsPer` 表示溢出（调用方 fail-closed）；行号 = 本 epoch 内的点号偏移。
template<int DD, bool FP16>
__aicore__ inline void RadiusCellScan(RadiusCellUB &u, const RadiusCoreArgs &a, int64_t epoch,
                                      int length, int ncell, const int *bins,
                                      const int *width, const float cuts[3][16], int *sizes) {
    for (int c=0; c<ncell; ++c) { sizes[c]=0; }
    for (int st=0; st<length; st+=u.slab) {
        int len = length-st < u.slab ? length-st : u.slab;
        int al = (len+63)&~63;
        RadiusCellLoad<DD,FP16>(u, a.y, epoch+st, len);
        auto words = u.mask.ReinterpretCast<uint32_t>();
        auto words64 = u.mask.ReinterpretCast<int64_t>();
        for (int c=0; c<ncell; ++c) {
            const int *bin = bins + 3*c;
            for (int d=0; d<DD; ++d) {
                if (bin[d]) { CompareScalar(u.cut(2*d), u.plane(d), cuts[d][bin[d]], CMPMODE::LT, al); }
                if (bin[d]+1<width[d]) { CompareScalar(u.cut(2*d+1), u.plane(d), cuts[d][bin[d]+1], CMPMODE::LT, al); }
            }
            PipeBarrier<PIPE_ALL>();
            for (int w=0; w<(len+63)/64; ++w) {
                uint64_t bits = ~0ull;
                for (int d=0; d<DD; ++d) {
                    if (bin[d]) { bits &= ~(uint64_t)u.cut(2*d).ReinterpretCast<int64_t>().GetValue(w); }
                    if (bin[d]+1<width[d]) { bits &= (uint64_t)u.cut(2*d+1).ReinterpretCast<int64_t>().GetValue(w); }
                }
                words64.SetValue(w,(int64_t)bits);
            }
            PipeBarrier<PIPE_ALL>();
            uint64_t count = 0;
            GatherMask(u.hits, u.stride.ReinterpretCast<int32_t>(), words, true, (uint32_t)len, {1,1,0,0}, count);
            PipeBarrier<PIPE_ALL>();
            auto rowsC = u.rowsOf(c);
            int found = sizes[c];
            int take = (u.rowsPer-found) < (int)count ? (u.rowsPer-found) : (int)count;
            for (int j=0; j<take; ++j) { rowsC.SetValue((uint32_t)(found+j), st + u.hits.GetValue(j)/(4*DD)); }
            found += take;
            if (take < (int)count) { sizes[c] = u.rowsPer+1; return; }   // 溢出哨兵
            sizes[c] = found;
        }
    }
}
'''

EXACT = r'''
template<int DD>
__aicore__ inline int RadiusCellExact(const RadiusCoreArgs &a, RadiusCellUB &u, int c, int64_t epoch,
                                      int first, int nq, int used) {
    const int al = (used+63)&~63;
    auto rowsC = u.rowsOf(c);
    auto ysC   = u.ysOf(c);
    auto cntC  = u.countsOf(c);
    int pending = 0;
    for (int q=0; q<nq; ++q) {
        int count = cntC.GetValue(q);
        if (count == a.k) { continue; }
        int64_t i = epoch + rowsC.GetValue(first+q);
        for (int d=0; d<DD; ++d) {
            auto v = d ? u.term : u.dist;
            Adds(v, u.packed(c,d), -ysC.GetValue(d*512+q), al);
            PipeBarrier<PIPE_V>();
            Mul(v,v,v,al);
            PipeBarrier<PIPE_V>();
            if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
        }
        CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
        PipeBarrier<PIPE_V>();
        uint64_t nh = 0;
        GatherMask(u.hits, u.packed(c,3).ReinterpretCast<int32_t>(), u.mask.ReinterpretCast<uint32_t>(),
                   true,(uint32_t)used,{1,1,0,0},nh);
        PipeBarrier<PIPE_ALL>();
        PipeBarrier<PIPE_ALL>();
        auto ids = u.hits.ReinterpretCast<float>();
        // ===== [v809 · 本包唯一机制变量] 本 packet 内就填满该行 ⇒ 整行两次 DMA 落盘
        //   等价性靠「干跑」：`!ignSame` 时标量只剔除 `id<0`，`ignSame` 时再剔除 `id==i`；
        //   前 k 个逐个读一遍、全部可接受 ⇒ 它们就是标量会写的那 k 个（同序）⇒ DMA 逐槽同值。
        //   任一条不满足 ⇒ 原标量循环原封不动（fail-closed）。
        if (count == 0 && (int)nh >= (int)a.k && a.k <= 256) {
            const int kk = (int)a.k;
            __gm__ int64_t *p0 = &a.o0[i*a.k];
            __gm__ int64_t *p1 = &a.o1[i*a.k];
            int ok = ((((uint64_t)(uintptr_t)p0) & 31u) == 0u && (((uint64_t)(uintptr_t)p1) & 31u) == 0u) ? 1 : 0;
            // [v867 · 改动二] 原版逐读 kk 次做干跑校验（64 × 7.4 cycle ≈ 474 cycle/查询，占 24%）。
            //   两条性质都能从构造上证明，于是只剩 1(+6) 次标量读：
            //   性质 A「前 kk 个都非负」：`hits` 是**按 lane 升序**压实出来的，填充槽在 `[end, used)` 的
            //     尾部 lanes ⇒ 压实后位于表尾；而改动①已让填充槽进不了掩码 ⇒ `nh` 全是真实命中。
            //     升序 ⇒ 只需查第 kk−1 个（末位）非负即可推得前 kk 个全非负。
            //   性质 B「id == i 至多出现一次」：id 严格升序 ⇒ 至多一次 ⇒ 二分 log2(256) ≤ 8 次代替 kk 次。
            if (ok) {
                float last = ids.GetValue((uint32_t)(kk-1));
                if (!(last >= 0.0f)) { ok = 0; }
                if (ok && a.ignSame) {
                    int lo = 0, hi = kk-1, hit = 0;
                    while (lo <= hi) {
                        int mid = (lo+hi) >> 1;
                        int v = (int)ids.GetValue((uint32_t)mid);
                        if (v == (int)i) { hit = 1; break; }
                        if (v < (int)i) { lo = mid+1; } else { hi = mid-1; }
                    }
                    if (hit) { ok = 0; }
                }
            }
            if (ok) {
                Duplicate(u.i32, (int32_t)i, kk);
                PipeBarrier<PIPE_V>();
                Cast(u.o0row, u.i32, RoundMode::CAST_NONE, kk);
                PipeBarrier<PIPE_V>();
                Cast(u.i32, ids, RoundMode::CAST_ROUND, kk);
                PipeBarrier<PIPE_V>();
                Cast(u.o1row, u.i32, RoundMode::CAST_NONE, kk);
                PipeBarrier<PIPE_ALL>();
                {
                    GlobalTensor<int64_t> g0;
                    GlobalTensor<int64_t> g1;
                    g0.SetGlobalBuffer(p0);
                    g1.SetGlobalBuffer(p1);
                    DataCopyPad(g0, u.o0row, {1, (uint32_t)(kk*8), 0, 0, 0});
                    DataCopyPad(g1, u.o1row, {1, (uint32_t)(kk*8), 0, 0, 0});
                }
                SetFlag<HardEvent::MTE3_V>(0);
                WaitFlag<HardEvent::MTE3_V>(0);
                cntC.SetValue(q, kk);
                continue;
            }
        }
        for (int j=0; j<(int)nh && count<a.k; ++j) {
            int id = (int)ids.GetValue(j);
            if (id<0 || (a.ignSame && id==i)) { continue; }
            a.o0[i*a.k+count] = i;
            a.o1[i*a.k+count] = id;
            ++count;
        }
        cntC.SetValue(q,count);
        pending += count < a.k;
        PipeBarrier<PIPE_ALL>();
    }
    return pending;
}
'''

# 压实段有两种写法：S1（1 次 GatherMask + DD 次 Gather）与 v940 原版（DD+1 次 GatherMask）
COMPACT_S1 = r'''        uint64_t count=0;
        // ===== [v1010 · S1] 压实 3 次 `GatherMask` → 1 次 + DD 次 count 长 `Gather`
        GatherMask(u.packed(c,3)[used].ReinterpretCast<int32_t>(),u.work.ReinterpretCast<int32_t>(),
                   u.mask.ReinterpretCast<uint32_t>(),true,(uint32_t)len,{1,1,0,0},count);
        PipeBarrier<PIPE_V>();
        {
            const int ag = ((int)count + 63) & ~63;
            if (ag) {
                auto off = u.dist.ReinterpretCast<int32_t>();
                Adds(u.term, u.packed(c,3)[used], -(float)st, ag);
                PipeBarrier<PIPE_V>();
                Maxs(u.term, u.term, 0.0f, ag);
                PipeBarrier<PIPE_V>();
                Mins(u.term, u.term, (float)(len-1), ag);
                PipeBarrier<PIPE_V>();
                Muls(u.term, u.term, 4.0f, ag);
                PipeBarrier<PIPE_V>();
                Cast(off, u.term, RoundMode::CAST_ROUND, ag);
                PipeBarrier<PIPE_V>();
                for (int d=0; d<DD; ++d) {
                    Gather(u.packed(c,d)[used], u.plane(d), off.ReinterpretCast<uint32_t>(), 0u, (uint32_t)ag);
                }
            }
        }
        PipeBarrier<PIPE_ALL>();
'''

COMPACT_V940 = r'''        auto mask = u.mask.ReinterpretCast<uint32_t>();
        uint64_t count=0;
        for (int d=0; d<DD; ++d) {
            auto dest = u.packed(c,d)[used].ReinterpretCast<int32_t>();
            GatherMask(dest,u.plane(d).ReinterpretCast<int32_t>(),mask,true,(uint32_t)len,{1,1,0,0},count);
        }
        GatherMask(u.packed(c,3)[used].ReinterpretCast<int32_t>(),u.work.ReinterpretCast<int32_t>(),
                   mask,true,(uint32_t)len,{1,1,0,0},count);
        PipeBarrier<PIPE_ALL>();
'''

GROUP_TAIL = r'''        int end = used+(int)count;
        used = (end+7)&~7;
        // [v867] 填充槽的坐标也填 FAR(1e30f)：距离 = inf > r2 ⇒ 结构上进不了掩码。
        for (int j=end; j<used; ++j) {
            for (int d=0; d<DD; ++d) { u.packed(c,d).SetValue((uint32_t)j, 1.0e30f); }
            u.packed(c,3).SetValue((uint32_t)j,-1.0f);
        }
        PipeBarrier<PIPE_ALL>();
        if (used && (used>=u.packet || st+len==a.n)) {
            if (!RadiusCellExact<DD>(a,u,c,epoch,first,nq,used)) { break; }
            used=0;
        }
    }
    for (int q=0; q<nq; ++q) {
        int64_t slot=(epoch+rowsC.GetValue(first+q))*a.k;
        for (int64_t j=cntC.GetValue(q); j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }
    }
}
'''


def group_block(compact):
    return (r'''
template<int DD, bool FP16>
__aicore__ inline void RadiusCellGroup(const RadiusCoreArgs &a, RadiusCellUB &u, int c, int64_t epoch,
                                       int first, int nq) {
    auto rowsC = u.rowsOf(c);
    auto ysC   = u.ysOf(c);
    auto cntC  = u.countsOf(c);
    float lo[3]={}, hi[3]={};
    for (int q=0; q<nq; ++q) {
        float p[3];
        RadiusLoadPoint<DD,FP16>(a.y,epoch+rowsC.GetValue(first+q),p[0],p[1],p[2]);
        for (int d=0; d<DD; ++d) {
            ysC.SetValue(d*512+q,p[d]);
            // Nonfinite coordinates cannot hit a finite r2; using zero only widens the box of finite rows.
            float v = (p[d]>=-3.402823466e38f && p[d]<=3.402823466e38f) ? p[d] : 0.0f;
            if (!q || v<lo[d]) { lo[d]=v; }
            if (!q || v>hi[d]) { hi[d]=v; }
        }
        cntC.SetValue(q,0);
    }
    int used=0;
    for (int st=0; st<a.n; st+=u.xslab) {
        int len = a.n-st < u.xslab ? (int)(a.n-st) : u.xslab;
        int al = (len+63)&~63;
        RadiusCellLoad<DD,FP16>(u,a.x,st,len);
        // ===== [v839] 点到盒距离改 clamp 形式（与旧式逐位同值）
        for (int d=0; d<DD; ++d) {
            auto v = d ? u.term : u.dist;
            Maxs(v,u.plane(d),lo[d],al);
            PipeBarrier<PIPE_V>();
            Mins(v,v,hi[d],al);
            PipeBarrier<PIPE_V>();
            Sub(u.work,u.plane(d),v,al);
            PipeBarrier<PIPE_V>();
            if (d) { Mul(v,u.work,u.work,al); PipeBarrier<PIPE_V>(); Add(u.dist,u.dist,v,al); }
            else   { Mul(u.dist,u.work,u.work,al); }
            PipeBarrier<PIPE_V>();
        }
        Adds(u.work,u.serial,(float)st,al);
        CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
        PipeBarrier<PIPE_V>();
''' + compact + GROUP_TAIL)


TAIL = r'''    RadiusCellUB u;
    LocalTensor<int64_t> stridePairs(TPosition::VECCALC,0,u.xslab/2);
    for (int j=0; j<u.xslab; j+=2) {
        uint64_t lo=(uint64_t)(j*DD*4), hi=(uint64_t)((j+1)*DD*4);
        stridePairs.SetValue(j/2,(int64_t)((hi<<32)|lo));
    }
    for (int j=0; j<8; ++j) { u.serial.SetValue(j,(float)j); }
    PipeBarrier<PIPE_ALL>();
    for (int span=8; span<u.xslab; span*=2) {
        Adds(u.serial[span],u.serial,(float)span,span);
        PipeBarrier<PIPE_V>();
    }
    // [S2] 本核占有的 cell 构成**连续区间**（ticket = cell·m/nc 单调不减）⇒ 只需两端点。
    //   区间长度可 > u.nc（例如本地单块驱动：一个核拥有全部 80 格）⇒ 按 u.nc 分批，
    //   每批各自重扫一遍查询点集（语义不变，只是回到未共享的 lane 数）。
    int cellLo=-1, cellHi=-1;
    for (int cell=0; cell<nc; ++cell) {
        int64_t ticket=(int64_t)cell*a.m/nc;
        if (ticket<qs0 || ticket>=qs1) { continue; }
        if (cellLo<0) { cellLo=cell; }
        cellHi=cell+1;
    }
    for (int base=cellLo; cellLo>=0 && base<cellHi; base+=u.nc) {
        int ncell = cellHi-base < u.nc ? cellHi-base : u.nc;
        int bins[12];
        for (int c=0; c<ncell; ++c) {
            int cell=base+c;
            bins[3*c+0]=cell%width[0];
            bins[3*c+1]=(cell/width[0])%width[1];
            bins[3*c+2]=cell/(width[0]*width[1]);
        }
        for (int64_t epoch=0; epoch<a.m; epoch+=65536) {
            int length=a.m-epoch<65536 ? (int)(a.m-epoch) : 65536;
            int sizes[4];
            RadiusCellScan<DD,FP16>(u,a,epoch,length,ncell,bins,width,cuts,sizes);
            bool full=false;
            for (int c=0; c<ncell; ++c) { if (sizes[c] > u.rowsPer) { full=true; } }
            // fail-closed：a.m ≤ 65536 由入口闸保证 ⇒ 恒单 epoch ⇒ 这里**一个字节输出都没写过**。
            if (full) { return false; }
            for (int c=0; c<ncell; ++c) {
                for (int first=0; first<sizes[c]; first+=512) {
                    RadiusCellGroup<DD,FP16>(a,u,c,epoch,first,sizes[c]-first<512 ? sizes[c]-first : 512);
                }
            }
        }
    }
    PipeBarrier<PIPE_ALL>();
    return true;
'''


def read_lines(path):
    with io.open(path, encoding='utf-8', newline='') as f:
        txt = f.read()
    return txt.split('\n')


def build(compact, outdir, donor_dir):
    src = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    L = read_lines(src)
    anchors = {1422: 'struct RadiusCellUB {',
               1487: '// Enumerate the half-open query cell. Complementing LT on the low edge assigns',
               1526: 'template<int DD>',
               1617: 'template<int DD, bool FP16>',
               1769: '    RadiusCellUB u;',
               1796: '    return true;'}
    for ln, want in anchors.items():
        got = L[ln-1]
        if got != want:
            raise SystemExit('anchor mismatch at %d: %r != %r' % (ln, got, want))
    seg = []
    seg += L[0:R1[0]-1]
    seg += STRUCT.split('\n')
    seg += L[R1[1]:R2[0]-1]
    seg += SCAN.split('\n')
    seg += L[R2[1]:R3[0]-1]
    seg += EXACT.split('\n')
    seg += L[R3[1]:R4[0]-1]
    seg += group_block(compact()).split('\n')
    seg += L[R4[1]:R5[0]-1]
    seg += TAIL.split('\n')
    seg += L[R5[1]:]
    text = '\n'.join(seg).replace('\r\n', '\n').replace('\r', '\n')
    if not os.path.isdir(outdir):
        os.makedirs(outdir)
    dstk = os.path.join(outdir, 'op_kernel')
    dsth = os.path.join(outdir, 'op_host')
    for d in (dstk, dsth):
        if not os.path.isdir(d):
            os.makedirs(d)
    with io.open(os.path.join(dstk, 'radius.cpp'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    for rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp'):
        shutil.copyfile(os.path.join(donor_dir, rel), os.path.join(outdir, rel))
    b = text.encode('utf-8')
    print('%-28s kernel bytes=%d  md5=%s  CR=%d  lines=%d'
          % (os.path.basename(outdir), len(b), hashlib.md5(b).hexdigest().upper(),
             b.count(b'\r'), text.count('\n')))


if __name__ == '__main__':
    # v1012 = v940 + S2（压实段保持 v940 原样）
    build(lambda: COMPACT_V940, os.path.join(OPS, 'v1012-cellcmpt2'),
          os.path.join(OPS, 'v940-c2vec'))
    # v1013 = v1010 + S2（S1 + S2 合成）
    build(lambda: COMPACT_S1, os.path.join(OPS, 'v1013-cellcmpt3'),
          os.path.join(OPS, 'v1010-cellcmpt1'))
