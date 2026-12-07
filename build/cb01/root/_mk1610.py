# -*- coding: utf-8 -*-
"""造 ops/radius/v1610-exactq4：cells 臂 `RadiusCellExact` 按 TQ 条查询打包算距离。

唯一变量 = `RadiusCellExact` 的距离算术（`Adds/Mul/Add` 共 5 条，L1535–L1542）。
`CompareScalar` / `GatherMask` / 快路径 / 标量尾 / 写回 **逐字不动**。

UB 布局（全部落在 `Exact` 期死区，见 NOTES）：
  xT  @ 24*1024 (plane(1), 2048 float)   yT @ 32*1024 (plane(2), 2048 float)
  ys  @ 120*1024 (term 前半, 2048)       cx @ 128*1024 (halves 首 2048 float)
  cy  @ 112*1024 (raw/dist 后半, 2048)   d2  @ 104*1024 (原 dist, capacity 4096)
alP = al 上取到 256 的倍数 ⇒ 每段元素偏移是 256 的倍数 ⇒ 字节偏移必 1024 的倍数 ⇒ 无对齐假设。
"""
import io, os, shutil, hashlib

SRC = 'ops/radius/v940-c2vec'
DST = 'ops/radius/v1610-exactq4'
K = 'op_kernel/radius.cpp'

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

src_md5 = hashlib.md5(io.open(os.path.join(SRC, K), 'rb').read()).hexdigest().upper()
P = os.path.join(DST, K)
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t

# ---- 锚点 1：函数头之后插入 TQ 计算与 xT/yT 铺宽 ----
A1 = """    const int al = (used+63)&~63;
    int pending = 0;
    for (int q=0; q<nq; ++q) {
        int count = u.counts.GetValue(q);"""
B1 = """    const int al = (used+63)&~63;
    // ===== [v1610 · 本包唯一机制变量] 查询打包 =====
    //   DD==2 时把 TQ 条查询的距离算术合成一次 `tp = nq2*alP` 宽的运算：
    //   原 5 条 op/查询（Adds,Mul,Adds,Mul,Add）=> 2*TQ+5 条 op / TQ 条查询。
    //   `CompareScalar` / `GatherMask` / 写回**保持逐查询**：GatherMask 的输出必须是逐查询压实的
    //   命中表，`-u.ys.GetValue()` 是逐查询标量，两者都摊不掉（见 NOTES §2 的 op 表）。
    //   alP = al 上取到 256 的倍数 ⇒ 段起始字节偏移全是 1024 的倍数 ⇒ 不引入任何对齐前提。
    const int alP = (al>0) ? ((al+255)&~255) : 256;
    int TQ = 1;
    if (DD == 2 && al > 0) {
        TQ = 2048 / alP;              // dist/term/halves/plane(1..2) 各只有 2048 float 可用
        if (TQ > 4) { TQ = 4; }       // 配置上限（唯一可调阈值）
        if (TQ < 2) { TQ = 1; }
    }
    auto xT = LocalTensor<float>(TPosition::VECCALC,  24*1024, 2048);
    auto yT = LocalTensor<float>(TPosition::VECCALC,  32*1024, 2048);
    auto ysT = LocalTensor<float>(TPosition::VECCALC, 120*1024, 2048);
    auto cxT = LocalTensor<float>(TPosition::VECCALC, 128*1024, 2048);
    auto cyT = LocalTensor<float>(TPosition::VECCALC, 112*1024, 2048);
    if (TQ >= 2) {
        // `u.packed(d)` 在整个 `Exact` 调用内不变 ⇒ 铺宽只做一次，摊到每组约 2/nq 条 op。
        for (int t2=0; t2<TQ; ++t2) {
            Adds(xT[t2*alP], u.packed(0), 0.0f, alP);
            Adds(yT[t2*alP], u.packed(1), 0.0f, alP);
        }
        PipeBarrier<PIPE_ALL>();
    }
    int gq = -1;
    int pending = 0;
    for (int q=0; q<nq; ++q) {
        int count = u.counts.GetValue(q);"""
assert t.count(A1) == 1
t = t.replace(A1, B1)

# ---- 锚点 2：距离算术 -> 分组路径 ----
A2 = """        for (int d=0; d<DD; ++d) {
            auto v = d ? u.term : u.dist;
            Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al);
            PipeBarrier<PIPE_V>();
            Mul(v,v,v,al);
            PipeBarrier<PIPE_V>();
            if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
        }
        CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
        PipeBarrier<PIPE_V>();"""
B2 = """        int q0 = q;
        if (TQ >= 2) {
            q0 = q - (q % TQ);
            if (gq != q0) {
                int nq2 = nq - q0; if (nq2 > TQ) { nq2 = TQ; }
                const int tp = nq2 * alP;
                for (int s=0; s<nq2; ++s) { Duplicate(ysT[s*alP], u.ys.GetValue(0*512+q0+s), alP); }
                PipeBarrier<PIPE_V>();
                Sub(cxT, xT, ysT, tp);
                PipeBarrier<PIPE_V>();
                Mul(cxT, cxT, cxT, tp);
                PipeBarrier<PIPE_V>();
                for (int s=0; s<nq2; ++s) { Duplicate(ysT[s*alP], u.ys.GetValue(1*512+q0+s), alP); }
                PipeBarrier<PIPE_V>();
                Sub(cyT, yT, ysT, tp);
                PipeBarrier<PIPE_V>();
                Mul(cyT, cyT, cyT, tp);
                PipeBarrier<PIPE_V>();
                Add(u.dist, cxT, cyT, tp);
                PipeBarrier<PIPE_V>();
                gq = q0;
            }
            CompareScalar(u.mask,u.dist[(q-q0)*alP],a.r2,CMPMODE::LE,al);
            PipeBarrier<PIPE_V>();
        } else {
            for (int d=0; d<DD; ++d) {
                auto v = d ? u.term : u.dist;
                Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al);
                PipeBarrier<PIPE_V>();
                Mul(v,v,v,al);
                PipeBarrier<PIPE_V>();
                if (d) { Add(u.dist,u.dist,v,al); PipeBarrier<PIPE_V>(); }
            }
            CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
            PipeBarrier<PIPE_V>();
        }"""
assert t.count(A2) == 1
t = t.replace(A2, B2)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
new_md5 = hashlib.md5(io.open(P, 'rb').read()).hexdigest().upper()
print('kernel  %d B / %d lines / CRLF=%d' % (len(t.encode('utf-8')), t.count('\n'), t.count('\r\n')))
print('src md5 %s\nnew md5 %s' % (src_md5, new_md5))
