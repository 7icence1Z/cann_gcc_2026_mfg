# -*- coding: utf-8 -*-
"""生成 ops/radius/v861-qtile ：query-tile 精确相 + 其配套整行向量落盘 + tile 坐标源。

基线 = v848-clamp-gridpair（kernel md5 1E7E00167D5DD706CEC44EC74213F31D，134104 B）
本脚本只做 5 处锚点替换（逐字断言），其余字节由 copytree 原样带过来。
"""
import hashlib
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v848-clamp-gridpair')
DST = os.path.join(ROOT, 'ops', 'radius', 'v861-qtile')
KF = os.path.join('op_kernel', 'radius.cpp')


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


src_k = rd(os.path.join(SRC, KF))
base_md5 = hashlib.md5(src_k.encode('utf-8')).hexdigest().upper()
assert base_md5 == '1E7E00167D5DD706CEC44EC74213F31D', base_md5
assert '\r\n' not in src_k
base_lines = src_k.count('\n')
print('[base] %d B  %d lines  md5 %s' % (len(src_k.encode('utf-8')), base_lines, base_md5))

s = src_k

# ---------------------------------------------------------------- R1: UB 结构体
A1 = """    LocalTensor<int64_t> o1row{TPosition::VECCALC, 16*1024+1024+2048, 256};
};
"""
B1 = """    LocalTensor<int64_t> o1row{TPosition::VECCALC, 16*1024+1024+2048, 256};
    // [v861] tile 池 + 整行落盘缓冲：池落在 plane(1)/plane(2) 死区 [21K,40K)（Exact 期间
    //   plane/raw 全不在用、下一块 slab 整块重写，同 v809 塞 plane(0) 死区的手法）⇒ UB 末端不增。
    static constexpr int tilePoolB = 19456;          // 40*1024 - 21*1024
    static constexpr int tilePool  = 21*1024;
    static constexpr int tileNhB   = 512;            // 池尾 512 B：每查询压实命中数
    static constexpr int tileNh    = 40*1024 - 512;
    static constexpr int tileLane  = 2048;           // AIV 向量宽度
    static constexpr int tileStage = 182272;         // [182272,190464) 8 KiB 整行落盘
    static constexpr int tileRowB  = 4096;           // 8 槽 × 64 槽位 × 8 B（row0 区 / row1 区各 4 KiB）
    //   切片区 A/B 各 2048 float（QT×ALF ≤ 2048 ⇒ 容量与 QT 无关），掩码区 2048 bit = 256 B。
    __aicore__ inline LocalTensor<float> tA() {
        return LocalTensor<float>(TPosition::VECCALC, (uint32_t)tilePool, (uint32_t)tileLane);
    }
    __aicore__ inline LocalTensor<float> tB() {
        return LocalTensor<float>(TPosition::VECCALC, (uint32_t)(tilePool+8192), (uint32_t)tileLane);
    }
    __aicore__ inline LocalTensor<uint8_t> tM() {
        return LocalTensor<uint8_t>(TPosition::VECCALC, (uint32_t)(tilePool+16384), 256);
    }
    __aicore__ inline LocalTensor<int32_t> tileNhT() {
        return LocalTensor<int32_t>(TPosition::VECCALC, (uint32_t)tileNh, 128);
    }
    __aicore__ inline LocalTensor<int64_t> trow0(int t, int64_t k) {
        return LocalTensor<int64_t>(TPosition::VECCALC, (uint32_t)(tileStage + (int)(t*k*8)), (uint32_t)k);
    }
    __aicore__ inline LocalTensor<int64_t> trow1(int t, int64_t k) {
        return LocalTensor<int64_t>(TPosition::VECCALC,
                                    (uint32_t)(tileStage + tileRowB + (int)(t*k*8)), (uint32_t)k);
    }
};
"""
assert s.count(A1) == 1
s = s.replace(A1, B1)

# 追加两条静态断言（原断言保留，末端仍是 182272）
A1b = 'static_assert(16*1024+1024+2048+2048 <= 24*1024, "v809 row buffers inside the dead plane(0) slab");\n'
B1b = A1b + (
    'static_assert(RadiusCellUB::tilePool + RadiusCellUB::tilePoolB == 40*1024, "v861 tile pool = plane(1)+plane(2) dead zone");\n'
    'static_assert(RadiusCellUB::tileStage + 2*RadiusCellUB::tileRowB <= 192512, "v861 whole-row stage inside 188 KiB UB");\n'
)
assert s.count(A1b) == 1
s = s.replace(A1b, B1b)

# ---------------------------------------------------------------- R2: Rows 坐标源
A2 = '        for (int j=0; j<(int)count; ++j) { u.rows.SetValue(found++, st + u.hits.GetValue(j)/(4*DD)); }\n'
B2 = """        // [v861 阶段 0] 取查询下标的同时把前 512 条的坐标抄进 u.ys（同一 lane 的 plane(d) 就是
        //   本块解交错结果，与 RadiusLoadPoint 逐位同值；fp16 两侧都是 half→float 精确升位）。
        for (int j=0; j<(int)count; ++j) {
            int64_t lane = (int64_t)u.hits.GetValue(j)/(4*DD);
            if (found < 512) {
                for (int d=0; d<DD; ++d) { u.ys.SetValue(d*512+found, u.plane(d).GetValue((uint32_t)lane)); }
            }
            u.rows.SetValue(found++, (uint16_t)(st + lane));
        }
"""
assert s.count(A2) == 1
s = s.replace(A2, B2)

# ---------------------------------------------------------------- R3: Group 前导用坐标源
A3 = """    float lo[3]={}, hi[3]={};
    for (int q=0; q<nq; ++q) {
        float p[3];
        RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),p[0],p[1],p[2]);
        for (int d=0; d<DD; ++d) {
            u.ys.SetValue(d*512+q,p[d]);
"""
B3 = """    float lo[3]={}, hi[3]={};
    // [v861 阶段 0] 坐标已由 RadiusCellRows 抄进 u.ys[first+q] ⇒ 省掉每查询一次 GM 标量读
    //   (~400 cycle)。first+nq>512 ⇒ 原样回退裸读；读下标 first+q>=写下标 q ⇒ 别名安全。
    const int ycached = (first + nq <= 512) ? 1 : 0;
    for (int q=0; q<nq; ++q) {
        float p[3];
        if (ycached) { for (int d=0; d<DD; ++d) { p[d] = u.ys.GetValue(d*512+first+q); } }
        else { RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),p[0],p[1],p[2]); }
        for (int d=0; d<DD; ++d) {
            u.ys.SetValue(d*512+q,p[d]);
"""
assert s.count(A3) == 1
s = s.replace(A3, B3)

# ---------------------------------------------------------------- R4: 逐查询函数改名（原路保留）
A4 = """template<int DD>
__aicore__ inline int RadiusCellExact(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                      int first, int nq, int used) {
"""
B4 = """// [v861] v848 的逐查询原路：一字不改地保留，`qt<2` 时逐位回退到这里（fail-closed）。
template<int DD>
__aicore__ inline int RadiusCellExactSerial(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                            int first, int nq, int used) {
"""
assert s.count(A4) == 1
s = s.replace(A4, B4)

# ---------------------------------------------------------------- R5: 插入 tile 主体
A5 = """template<int DD, bool FP16>
__aicore__ inline void RadiusCellGroup(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                       int first, int nq) {
"""
B5 = """// [v861 阶段 2] 把本 packet 新填的槽位 [c0,c1) 两行一次 DMA 落盘。
//   头部未对齐 4 槽（=32 B）的 ≤3 个槽走标量补齐，其余块 `DataCopyPad` ⇒ 基址恒 32 B 对齐
//   （`i*k` 是 8 的倍数且 `(&o0[0])&63==0`，见 `RadiusQueryCells` 的入臂门）。
__aicore__ inline void RadiusRowFlush(const RadiusCoreArgs &a, int64_t i, int c0, int c1,
                                      const LocalTensor<int64_t> &r0, const LocalTensor<int64_t> &r1) {
    const int64_t base = i*a.k;
    int head = (int)(((base + c0) & 3) ? (4 - ((base + c0) & 3)) : 0);
    if (head > c1-c0) { head = c1-c0; }
    for (int j=0; j<head; ++j) {
        a.o0[base+c0+j] = r0.GetValue((uint32_t)(c0+j));
        a.o1[base+c0+j] = r1.GetValue((uint32_t)(c0+j));
    }
    const int b0 = c0+head;
    if (b0 >= c1) { return; }
    PipeBarrier<PIPE_ALL>();
    GlobalTensor<int64_t> g0;
    GlobalTensor<int64_t> g1;
    g0.SetGlobalBuffer(&a.o0[base+b0]);
    g1.SetGlobalBuffer(&a.o1[base+b0]);
    DataCopyPad(g0, r0[b0], {1, (uint32_t)((c1-b0)*8), 0, 0, 0});
    DataCopyPad(g1, r1[b0], {1, (uint32_t)((c1-b0)*8), 0, 0, 0});
    SetFlag<HardEvent::MTE3_V>(0);
    WaitFlag<HardEvent::MTE3_V>(0);
}

// ===== [v861] query-tile 精确相：QT 条查询塞进一次满宽 2048 lane 运算 + 配套整行向量落盘 =====
//   每条查询的候选切片 ALF = max(256, align64(used))；QT = min(8, 2048/ALF, 512/k) ⇒ QT×ALF <= 2048。
//   V 相：逐查询把 (p_d - y_d) 窄写进切片 [A(q), B(q))，然后对整段 QT×ALF 一次 Mul/Mul/Add/CompareScalar
//   （这就是把 1/8 宽度的浪费补回来：逐查询算 6 条窄指令 ⇒ 每查询 ~2 条窄 + 3/QT 条满宽）。
//   切片 [used, ALF) 的陈旧值可能让掩码置位，但 GatherMask 的 calCount 只吃前 used lane ⇒ 无假命中。
//   S 相：逐查询按各自掩码压实（calCount=used，升序）到 A 切片，再攒进 UB 整行缓冲并分段 DMA 落盘。
//   逐查询计数器仍是 u.counts，候选池顺序仍是全局扫描序 ⇒ first-K 截断点逐项不变。
template<int DD>
__aicore__ inline int RadiusCellExact(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                      int first, int nq, int used) {
    const int al = (used+63)&~63;
    const int alf = (al < 256) ? 256 : al;
    int qt = (int)(RadiusCellUB::tileLane/alf);
    if (qt > 8) { qt = 8; }
    if (a.k > 0 && a.k <= 512) {
        int lim = (int)(512/a.k);
        if (qt > lim) { qt = lim; }
    } else { qt = 0; }
    if (qt < 1 || alf > RadiusCellUB::tileLane) { return RadiusCellExactSerial<DD>(a,u,epoch,first,nq,used); }
    int pending = 0;
    for (int q0=0; q0<nq; q0+=qt) {
        const int qe = (q0+qt < nq) ? q0+qt : nq;
        const int n = qe-q0;
        for (int q=q0; q<qe; ++q) {
            const uint32_t off = (uint32_t)((q-q0)*alf);
            Adds(u.tA()[off], u.packed(0), -u.ys.GetValue(q), alf);
            PipeBarrier<PIPE_V>();
            Adds(u.tB()[off], u.packed(1), -u.ys.GetValue(512+q), alf);
            PipeBarrier<PIPE_V>();
        }
        Mul(u.tA(), u.tA(), u.tA(), n*alf);
        PipeBarrier<PIPE_V>();
        Mul(u.tB(), u.tB(), u.tB(), n*alf);
        PipeBarrier<PIPE_V>();
        Add(u.tB(), u.tB(), u.tA(), n*alf);
        PipeBarrier<PIPE_V>();
        for (int d=2; d<DD; ++d) {
            for (int q=q0; q<qe; ++q) {
                Adds(u.tA()[(uint32_t)((q-q0)*alf)], u.packed(d), -u.ys.GetValue(d*512+q), alf);
                PipeBarrier<PIPE_V>();
            }
            Mul(u.tA(), u.tA(), u.tA(), n*alf);
            PipeBarrier<PIPE_V>();
            Add(u.tB(), u.tB(), u.tA(), n*alf);
            PipeBarrier<PIPE_V>();
        }
        CompareScalar(u.tM(), u.tB(), a.r2, CMPMODE::LE, n*alf);
        PipeBarrier<PIPE_ALL>();
        for (int q=q0; q<qe; ++q) {
            if (u.counts.GetValue(q) == (int32_t)a.k) { continue; }
            uint64_t nh = 0;
            GatherMask(u.tA()[(uint32_t)((q-q0)*alf)].ReinterpretCast<int32_t>(),
                       u.packed(3).ReinterpretCast<int32_t>(),
                       u.tM()[(uint32_t)((q-q0)*(alf/8))].ReinterpretCast<uint32_t>(),
                       true, (uint32_t)used, {1,1,0,0}, nh);
            u.tileNhT().SetValue(q-q0, (int32_t)nh);
        }
        PipeBarrier<PIPE_ALL>();
        for (int q=q0; q<qe; ++q) {
            int count = (int)u.counts.GetValue(q);
            if (count >= (int)a.k) { continue; }
            const int64_t i = epoch + u.rows.GetValue(first+q);
            auto ids = u.tA()[(uint32_t)((q-q0)*alf)].ReinterpretCast<float>();
            auto r0 = u.trow0(q-q0, a.k);
            auto r1 = u.trow1(q-q0, a.k);
            const int c0 = count;
            const int nh = (int)u.tileNhT().GetValue(q-q0);
            for (int j=0; j<nh && count<(int)a.k; ++j) {
                int id = (int)ids.GetValue((uint32_t)j);
                if (id<0 || (a.ignSame && id==i)) { continue; }
                r0.SetValue((uint32_t)count, i);
                r1.SetValue((uint32_t)count, (int64_t)id);
                ++count;
            }
            u.counts.SetValue(q, count);
            pending += (count < (int)a.k) ? 1 : 0;
            if (count > c0) { RadiusRowFlush(a, i, c0, count, r0, r1); }
        }
        PipeBarrier<PIPE_ALL>();
    }
    return pending;
}

template<int DD, bool FP16>
__aicore__ inline void RadiusCellGroup(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                       int first, int nq) {
"""
assert s.count(A5) == 1
s = s.replace(A5, B5)

# ---------------------------------------------------------------- R6: 尾部空槽向量铺底
A6 = """    for (int q=0; q<nq; ++q) {
        int64_t slot=(epoch+u.rows.GetValue(first+q))*a.k;
        for (int64_t j=u.counts.GetValue(q); j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }
    }
"""
B6 = """    // [v861 配套] 尾部空槽 (-1,-1)：逐槽标量 GM 存 → 常驻 -1 铺底 + 对齐段 DataCopyPad。
    //   稀疏判题密度下 54 个尾槽×2 = 108 次标量 GM 存/查询，是写回段的大头（DECOMP_1124：写回 56%，
    //   其中 84% 是尾槽）。只把对齐 4 槽之后的连续段交给 DMA，头部 ≤3 槽标量 ⇒ 基址恒 32 B 对齐。
    for (int q=0; q<nq; ++q) {
        const int count = (int)u.counts.GetValue(q);
        if (count >= (int)a.k) { continue; }
        const int64_t i = epoch + u.rows.GetValue(first+q);
        const int64_t slot = i*a.k;
        int head = (int)(((slot + count) & 3) ? (4 - ((slot + count) & 3)) : 0);
        if (head > (int)a.k - count) { head = (int)a.k - count; }
        for (int j=0; j<head; ++j) { a.o0[slot+count+j]=-1; a.o1[slot+count+j]=-1; }
        const int64_t b0 = count + head;
        if (b0 >= a.k) { continue; }
        if (a.k > 512) {
            for (int64_t j=b0; j<a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }
            continue;
        }
        auto neg = u.trow0(0, a.k).ReinterpretCast<int32_t>();
        Duplicate(neg, (int32_t)-1, (uint32_t)(2*a.k));
        PipeBarrier<PIPE_ALL>();
        GlobalTensor<int64_t> g0;
        GlobalTensor<int64_t> g1;
        g0.SetGlobalBuffer(&a.o0[slot+b0]);
        g1.SetGlobalBuffer(&a.o1[slot+b0]);
        auto nrow = u.trow0(0, a.k);
        DataCopyPad(g0, nrow[(uint32_t)b0], {1, (uint32_t)((a.k-b0)*8), 0, 0, 0});
        DataCopyPad(g1, nrow[(uint32_t)b0], {1, (uint32_t)((a.k-b0)*8), 0, 0, 0});
        SetFlag<HardEvent::MTE3_V>(0);
        WaitFlag<HardEvent::MTE3_V>(0);
    }
"""
assert s.count(A6) == 1
s = s.replace(A6, B6)

# ------------------------------------------------- R7: 串行回退路也吃整行落盘（前向声明 + 命中改 UB 存）
A7a = """template<int DD>
__aicore__ inline int RadiusCellExactSerial(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,"""
B7a = """__aicore__ inline void RadiusRowFlush(const RadiusCoreArgs &a, int64_t i, int c0, int c1,
                                      const LocalTensor<int64_t> &r0, const LocalTensor<int64_t> &r1);
template<int DD>
__aicore__ inline int RadiusCellExactSerial(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,"""
assert s.count(A7a) == 1
s = s.replace(A7a, B7a)

A7b = """        for (int j=0; j<(int)nh && count<a.k; ++j) {
            int id = (int)ids.GetValue(j);
            if (id<0 || (a.ignSame && id==i)) { continue; }
            a.o0[i*a.k+count] = i;
            a.o1[i*a.k+count] = id;
            ++count;
        }
        u.counts.SetValue(q,count);"""
B7b = """        // [v861 配套] 串行回退路（ALF>2048 或 k>512）同样把命中先攒进 UB 整行缓冲再分段 DMA：
        //   稀疏判题密度下命中环的 2 次标量 GM 存/命中是写回段的一部分，两条路共用同一个落盘助手。
        const int sc0 = count;
        if (a.k <= 512) {
            auto s0 = u.trow0(0, a.k);
            auto s1 = u.trow1(0, a.k);
            for (int j=0; j<(int)nh && count<a.k; ++j) {
                int id = (int)ids.GetValue(j);
                if (id<0 || (a.ignSame && id==i)) { continue; }
                s0.SetValue((uint32_t)count, i);
                s1.SetValue((uint32_t)count, (int64_t)id);
                ++count;
            }
            if (count > sc0) { RadiusRowFlush(a, i, sc0, count, s0, s1); }
        } else {
            for (int j=0; j<(int)nh && count<a.k; ++j) {
                int id = (int)ids.GetValue(j);
                if (id<0 || (a.ignSame && id==i)) { continue; }
                a.o0[i*a.k+count] = i;
                a.o1[i*a.k+count] = id;
                ++count;
            }
        }
        u.counts.SetValue(q,count);"""
assert s.count(A7b) == 1
s = s.replace(A7b, B7b)

assert '\r\n' not in s
print('[new ] %d B  +%d B  %d lines (+%d)'
      % (len(s.encode('utf-8')), len(s.encode('utf-8'))-len(src_k.encode('utf-8')),
         s.count('\n'), s.count('\n')-base_lines))

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
wr(os.path.join(DST, KF), s)
assert '\r\n' not in rd(os.path.join(DST, KF))
# 生成器会 rmtree 整个包目录 ⇒ 把手写的 NOTES 从 build/qtile2/ 拷回来
_n = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'qtile2', 'NOTES_v861.md')
if os.path.isfile(_n):
    shutil.copyfile(_n, os.path.join(DST, 'NOTES.md'))
new_md5 = hashlib.md5(s.encode('utf-8')).hexdigest().upper()
print('[done] %s  md5 %s' % (DST, new_md5))
