# -*- coding: utf-8 -*-
"""建 v736-qcells-exact2 = v735 之上把 `RadiusCellExact` 改成**两查询一批**（唯一变量）。

F（每查询固定开销 ≈1400 cycle）的大头是屏障：现在每个查询结束前后要 2 次 `PIPE_ALL`
（`GatherMask` 之后必须的 V→S、以及计数后的收尾）＋每维 3 次 `PIPE_V`。两个查询**共享同一组屏障**
⇒ 每查询的屏障数**减半**，而向量算符条数**完全不变**（同一组 Adds/Mul/Add 各做两遍）。

UB 全部借位，零新增字节：
  dB    = plane(0)+plane(1) 的连续 16 KB（Exact 期间两平面已死，sweep 结束后会重载）
  termB = u.work @136K（与 hits 同址；累加阶段用，gather 阶段让给 hits）
  mkB   = cut(0)+cut(1) @152.5K（Rows 用完即死）
  hitB  = u.term @120K（累加结束即死；与 halves 重叠但 halves 在 load 后已死）
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v735-qcells-ncby-n"
DST = r"ops\radius\v736-qcells-exact2"
if os.path.isdir(DST):
    raise SystemExit("目标目录已存在：" + DST)
os.makedirs(DST)
for f in ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
          "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]:
    d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(SRC, f), d)

p = os.path.join(DST, "op_kernel/radius.cpp")
txt = io.open(p, encoding="utf-8", newline="").read()
assert "\r\n" not in txt

OLD = '''template<int DD>
__aicore__ inline int RadiusCellExact(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                      int first, int nq, int used) {
    const int al = (used+63)&~63;
    int pending = 0;
    for (int q=0; q<nq; ++q) {
        int count = u.counts.GetValue(q);
        if (count == a.k) { continue; }
        int64_t i = epoch + u.rows.GetValue(first+q);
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
        uint64_t nh = 0;
        GatherMask(u.hits, u.packed(3).ReinterpretCast<int32_t>(), u.mask.ReinterpretCast<uint32_t>(),
                   true,(uint32_t)used,{1,1,0,0},nh);
        PipeBarrier<PIPE_ALL>();
        auto ids = u.hits.ReinterpretCast<float>();
        for (int j=0; j<(int)nh && count<a.k; ++j) {
            int id = (int)ids.GetValue(j);
            if (id<0 || (a.ignSame && id==i)) { continue; }
            a.o0[i*a.k+count] = i;
            a.o1[i*a.k+count] = id;
            ++count;
        }
        u.counts.SetValue(q,count);
        pending += count < a.k;
        PipeBarrier<PIPE_ALL>();
    }
    return pending;
}'''

NEW = '''template<int DD>
__aicore__ inline int RadiusCellExact(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                      int first, int nq, int used) {
    const int al = (used+63)&~63;
    //   [v736 · 本包唯一变量] 两查询一批：向量算符条数不变，**每查询的 PIPE_V / PIPE_ALL 数减半**
    //   （两查询共享同一组屏障）。四个副张量全部借位，不新增一字节 UB：
    //     dB    = plane(0)+plane(1) 连续 16 KB —— Exact 期间两平面已死（下一次 slab 会重载）
    //     termB = u.work @136K（与 hits 同址）—— 累加阶段当第二累加器，gather 阶段让给 hits
    //     mkB   = cut(0)+cut(1) @152.5K —— 只有 Rows 用，Exact 期间已死
    //     hitB  = u.term @120K —— 累加结束即死（与 halves 重叠，halves 在 load 后已死）
    auto dB    = LocalTensor<float>(TPosition::VECCALC, (uint32_t)(16*1024),  (uint32_t)RadiusCellUB::capacity);
    auto termB = LocalTensor<float>(TPosition::VECCALC, (uint32_t)(136*1024),(uint32_t)RadiusCellUB::capacity);
    auto mkB   = LocalTensor<uint8_t>(TPosition::VECCALC, (uint32_t)(152*1024+512), (uint32_t)(RadiusCellUB::capacity/8));
    auto hitB  = LocalTensor<int32_t>(TPosition::VECCALC, (uint32_t)(120*1024),(uint32_t)RadiusCellUB::capacity);
    int pending = 0;
    for (int q=0; q<nq; q+=2) {
        bool two = (q+1 < nq);
        int qb = two ? (q+1) : q;
        int cA = u.counts.GetValue(q);
        int cB = two ? u.counts.GetValue(qb) : a.k;
        if (cA == a.k && cB == a.k) { continue; }
        int64_t iA = epoch + u.rows.GetValue(first+q);
        int64_t iB = two ? (epoch + u.rows.GetValue(first+qb)) : iA;
        for (int d=0; d<DD; ++d) {
            auto vA = d ? u.term : u.dist;
            auto vB = d ? termB  : dB;
            Adds(vA, u.packed(d), -u.ys.GetValue(d*512+q), al);
            if (two) { Adds(vB, u.packed(d), -u.ys.GetValue(d*512+qb), al); }
            PipeBarrier<PIPE_V>();
            Mul(vA,vA,vA,al);
            if (two) { Mul(vB,vB,vB,al); }
            PipeBarrier<PIPE_V>();
            if (d) {
                Add(u.dist,u.dist,vA,al);
                if (two) { Add(dB,dB,vB,al); }
                PipeBarrier<PIPE_V>();
            }
        }
        CompareScalar(u.mask,u.dist,a.r2,CMPMODE::LE,al);
        if (two) { CompareScalar(mkB,dB,a.r2,CMPMODE::LE,al); }
        PipeBarrier<PIPE_V>();
        uint64_t nhA = 0, nhB = 0;
        GatherMask(u.hits, u.packed(3).ReinterpretCast<int32_t>(), u.mask.ReinterpretCast<uint32_t>(),
                   true,(uint32_t)used,{1,1,0,0},nhA);
        if (two) {
            GatherMask(hitB, u.packed(3).ReinterpretCast<int32_t>(), mkB.ReinterpretCast<uint32_t>(),
                       true,(uint32_t)used,{1,1,0,0},nhB);
        }
        PipeBarrier<PIPE_ALL>();
        if (cA < a.k) {
            auto idsA = u.hits.ReinterpretCast<float>();
            for (int j=0; j<(int)nhA && cA<a.k; ++j) {
                int id = (int)idsA.GetValue(j);
                if (id<0 || (a.ignSame && id==iA)) { continue; }
                a.o0[iA*a.k+cA] = iA;
                a.o1[iA*a.k+cA] = id;
                ++cA;
            }
            u.counts.SetValue(q,cA);
        }
        if (two && cB < a.k) {
            auto idsB = hitB.ReinterpretCast<float>();
            for (int j=0; j<(int)nhB && cB<a.k; ++j) {
                int id = (int)idsB.GetValue(j);
                if (id<0 || (a.ignSame && id==iB)) { continue; }
                a.o0[iB*a.k+cB] = iB;
                a.o1[iB*a.k+cB] = id;
                ++cB;
            }
            u.counts.SetValue(qb,cB);
        }
        pending += (cA < a.k) + (cB < a.k);
        PipeBarrier<PIPE_ALL>();
    }
    return pending;
}'''

assert txt.count(OLD) == 1, "函数锚点命中 %d 次" % txt.count(OLD)
txt = txt.replace(OLD, NEW)
io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v735 = 160736, Δ=%+d)" % (len(raw) - 160736))
assert "for (int q=0; q<nq; q+=2)" in txt
print("锚点自检 OK")
