# -*- coding: utf-8 -*-
"""v2402-c5cells / op_kernel/radius.cpp 唯一机制变量补丁:
候选表空间四分 (RadiusCellExact4) + ExactFast 候选基址参数 cbase。
只改 op_kernel/radius.cpp; 写出用 LF."""
import io, sys, hashlib

P = 'ops/radius/v2402-c5cells/op_kernel/radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in s
orig_md5 = hashlib.md5(s.encode('utf-8')).hexdigest()
print('before md5', orig_md5, 'bytes', len(s.encode('utf-8')))

# ---------- C: ExactFast 加 cbase ----------
SIG_OLD = """__aicore__ inline void RadiusCellExactFast(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                           int first, int nq, int used) {"""
SIG_NEW = """__aicore__ inline void RadiusCellExactFast(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                           int first, int nq, int used, int cbase) {"""
assert s.count(SIG_OLD) == 1, s.count(SIG_OLD)
s = s.replace(SIG_OLD, SIG_NEW)

# 在文件行轴上定位 ExactFast 函数体, 只在该范围内替换 packed 引用
lines = s.split('\n')
i0 = next(i for i, t in enumerate(lines) if t.startswith('__aicore__ inline void RadiusCellExactFast('))
i1 = next(i for i, t in enumerate(lines) if i > i0 and t.startswith('    }') and lines[i+1].startswith('}'))
print('ExactFast body lines %d..%d' % (i0+1, i1+1))
npk = 0
for i in range(i0, i1+1):
    t = lines[i]
    if 'u.packed(d)' in t:
        npk += t.count('u.packed(d)')
        lines[i] = t.replace('u.packed(d)', 'u.packed(d)[cbase]')
    if 'u.packed(3)' in t:
        npk += t.count('u.packed(3)')
        lines[i] = lines[i].replace('u.packed(3)', 'u.packed(3)[cbase]')
print('packed refs retargeted in ExactFast:', npk)
s = '\n'.join(lines)

# ---------- 其余 ExactFast 调用点必须补 cbase=0 ----------
import re
calls = [m.start() for m in re.finditer(r'RadiusCellExactFast<DD>\(', s)]
print('ExactFast call sites:', len(calls))
# 先看每个调用点的文本（用于判定）
for c in calls:
    print('  ...', s[max(0, c-90):c+110].replace('\n', ' | '))

CALLN = s.count('RadiusCellExactFast<DD>(a,u,epoch,first,nq,used)')
print('literal call pattern count:', CALLN)

# ---------- A: 插入 RadiusCellExact4 ----------
ANCHOR = """template<int DD, bool FP16>
__aicore__ inline void RadiusCellGroup(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
"""
assert s.count(ANCHOR) == 1

HELPER = r"""// ===== [v2402 · 本包唯一机制变量] 候选表空间四分 `RadiusCellExact4` =====
// 现状: 一组查询 `nq` 条 x 整张候选表 `used` 条 = `nq*used` 个距离对全部要算一遍。
// 改成: 按位置把本组查询切成四段"空间上相邻"的连续子段; 每段只在自己那一份候选表上复核。
// 保守性(为什么语义不变):
//   段 k 的每条查询都落在它自己的 bbox(bucket k) 内, 而复核判据仍是"点到 bbox 的距离 <= r"(与主筛逐字同一判据)
//   => 段候选集 ⊇ 该段所有查询的 r-邻域; GatherMask 压实保序 => 点仍是升序 => first-K 截断与 (-1,-1) 空槽不变。
// 代价: 每段一次盒测(14 op/候选) + 一次压实(4 GatherMask/候选); 收益: 精确复核的候选数约 /4。
// UB: 暂存区只借扫点已结束的死区 u.raw(3*2048 float) 与 u.plane(0)(2048 float), 不改 RadiusCellUB 布局,
//     且四段压实全部在第一次 ExactFast 之前完成(ExactFast 会复用 plane(0))/plane(2)/rows 等别名区)。
// 失败即返回 false, 调用方沿原路走单表: 此时 packed 尚未被改动(只重排了本组查询次序, 对单表路径无影响)。
template<int DD>
__aicore__ inline bool RadiusCellExact4(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                        int first, int nq, int used) {
    if (DD != 3 || nq < 12 || used < 256 || used > u.slab) { return false; }
    const int al = (used+63)&~63;
    // ---- 0) 取两条最宽轴 A,B(切分方向) ----
    float mn[3], mx[3];
    int ax[3] = {0,1,2};
    for (int d=0; d<3; ++d) {
        mn[d] = u.ys.GetValue(d*512+first);
        mx[d] = mn[d];
        for (int q=1; q<nq; ++q) {
            const float v = u.ys.GetValue(d*512+first+q);
            if (v<mn[d]) { mn[d]=v; }
            if (v>mx[d]) { mx[d]=v; }
        }
    }
    for (int i=0; i<3; ++i) {
        for (int j=i+1; j<3; ++j) {
            if (mx[ax[j]]-mn[ax[j]] > mx[ax[i]]-mn[ax[i]]) { const int t=ax[i]; ax[i]=ax[j]; ax[j]=t; }
        }
    }
    const int A = ax[0], B = ax[1];
    if (!(mx[A] > mn[A]) || !(mx[B] > mn[B])) { return false; }
    const float midA = 0.5f*(mn[A]+mx[A]);
    const float midB = 0.5f*(mn[B]+mx[B]);
    // ---- 1) 落桶计数 + 前缀和 ----
    int base[5] = {0,0,0,0,0};
    for (int q=0; q<nq; ++q) {
        const int k = (u.ys.GetValue(A*512+first+q) >= midA ? 1 : 0)
                    + (u.ys.GetValue(B*512+first+q) >= midB ? 2 : 0);
        base[k+1] = base[k+1] + 1;
    }
    for (int k=1; k<5; ++k) { base[k] = base[k] + base[k-1]; }
    int nz = 0;
    for (int k=0; k<4; ++k) { if (base[k+1] > base[k]) { nz = nz + 1; } }
    if (nz < 3) { return false; }
    // ---- 2) 暂存四个候选平面(3 坐标 + 绝对下标) 到死区, 并把 [used,al) 中毒尾置干净 ----
    LocalTensor<float> s0 = u.raw, s1 = u.raw[u.slab], s2 = u.raw[2*u.slab];
    LocalTensor<float> sI = u.plane(0);
    Adds(s0, u.packed(0), 0.0f, al);
    Adds(s1, u.packed(1), 0.0f, al);
    Adds(s2, u.packed(2), 0.0f, al);
    Adds(sI, u.packed(3), 0.0f, al);
    PipeBarrier<PIPE_V>();
    if (al > used) {
        const uint32_t tg = (uint32_t)(al-used);
        Duplicate(s0[used], 1.0e30f, tg);
        Duplicate(s1[used], 1.0e30f, tg);
        Duplicate(s2[used], 1.0e30f, tg);
        Duplicate(sI[used], -1.0f, tg);
    }
    PipeBarrier<PIPE_ALL>();
    // ---- 3) 本组查询稳定重排: 行号与坐标一起搬(u.term 当暂存, 每段算 bbox 之后才复用) ----
    auto w16 = u.term.template ReinterpretCast<uint16_t>();
    for (int q=0; q<nq; ++q) { w16.SetValue(q, u.rows.GetValue(first+q)); }
    for (int d=0; d<3; ++d) {
        for (int q=0; q<nq; ++q) { u.term.SetValue(512+d*512+q, u.ys.GetValue(d*512+first+q)); }
    }
    int pos[4];
    for (int k=0; k<4; ++k) { pos[k] = base[k]; }
    for (int q=0; q<nq; ++q) {
        const int k = (u.term.GetValue(512+A*512+q) >= midA ? 1 : 0)
                    + (u.term.GetValue(512+B*512+q) >= midB ? 2 : 0);
        const int p = pos[k];
        pos[k] = p+1;
        u.rows.SetValue(first+p, w16.GetValue(q));
        for (int d=0; d<3; ++d) { u.ys.SetValue(d*512+first+p, u.term.GetValue(512+d*512+q)); }
    }
    PipeBarrier<PIPE_ALL>();
    // ---- 4) 每段的 bbox ----
    int qs4[4], qn4[4];
    float blo[4][3], bhi[4][3];
    for (int k=0; k<4; ++k) {
        qs4[k] = base[k];
        qn4[k] = base[k+1]-base[k];
        for (int d=0; d<3; ++d) { blo[k][d] = 0.0f; bhi[k][d] = 0.0f; }
        for (int q=0; q<qn4[k]; ++q) {
            for (int d=0; d<3; ++d) {
                const float v = u.ys.GetValue(d*512+first+qs4[k]+q);
                if (!q || v<blo[k][d]) { blo[k][d]=v; }
                if (!q || v>bhi[k][d]) { bhi[k][d]=v; }
            }
        }
    }
    // ---- 5) 每段一次盒测 + 计数压实(掩码进 u.cut(k), 计数进 cnt4) ----
    int cnt4[4] = {0,0,0,0};
    for (int k=0; k<4; ++k) {
        if (qn4[k] <= 0) { continue; }
        for (int d=0; d<3; ++d) {
            LocalTensor<float> pl = (d==0) ? s0 : ((d==1) ? s1 : s2);
            LocalTensor<float> v  = (d==0) ? u.dist : u.term;
            Maxs(v, pl, blo[k][d], al);
            PipeBarrier<PIPE_V>();
            Mins(v, v, bhi[k][d], al);
            PipeBarrier<PIPE_V>();
            Sub(u.work, pl, v, al);
            PipeBarrier<PIPE_V>();
            if (d) { Mul(v, u.work, u.work, al); PipeBarrier<PIPE_V>(); Add(u.dist, u.dist, v, al); }
            else   { Mul(u.dist, u.work, u.work, al); }
            PipeBarrier<PIPE_V>();
        }
        CompareScalar(u.cut(k), u.dist, a.r2, CMPMODE::LE, al);
        PipeBarrier<PIPE_ALL>();
        uint64_t cc = 0;
        GatherMask(u.work.template ReinterpretCast<int32_t>(), s0.template ReinterpretCast<int32_t>(),
                   u.cut(k).template ReinterpretCast<uint32_t>(), true, (uint32_t)al, {1,1,0,0}, cc);
        PipeBarrier<PIPE_ALL>();
        cnt4[k] = (int)cc;
        if (cnt4[k] <= 0) { return false; }          // 该段无候选 => 退回单表(完整表仍在)
    }
    // ---- 6) 容量闸: 四段压实后总长必须装进 packed 的 capacity ----
    int off4[4] = {0,0,0,0};
    int tot = 0;
    for (int k=0; k<4; ++k) {
        if (qn4[k] <= 0) { continue; }
        off4[k] = tot;
        tot = tot + ((cnt4[k]+63)&~63);
    }
    if (tot > u.capacity) { return false; }
    // ---- 7) 四段全部压实进 packed(基址分段), 全部在第一次 ExactFast 之前完成 ----
    for (int k=0; k<4; ++k) {
        if (qn4[k] <= 0) { continue; }
        const int off = off4[k];
        const int uu  = (cnt4[k]+7)&~7;
        const int aa  = (cnt4[k]+63)&~63;
        uint64_t cc = 0;
        for (int d=0; d<3; ++d) {
            LocalTensor<float> pl = (d==0) ? s0 : ((d==1) ? s1 : s2);
            GatherMask(u.packed(d)[off].template ReinterpretCast<int32_t>(),
                       pl.template ReinterpretCast<int32_t>(),
                       u.cut(k).template ReinterpretCast<uint32_t>(), true, (uint32_t)al, {1,1,0,0}, cc);
        }
        GatherMask(u.packed(3)[off].template ReinterpretCast<int32_t>(),
                   sI.template ReinterpretCast<int32_t>(),
                   u.cut(k).template ReinterpretCast<uint32_t>(), true, (uint32_t)al, {1,1,0,0}, cc);
        PipeBarrier<PIPE_ALL>();
        const uint32_t tgn = (uint32_t)(aa-uu);
        if (tgn > 0) {
            for (int d=0; d<3; ++d) { Duplicate(u.packed(d)[off+uu], 1.0e30f, tgn); }
            Duplicate(u.packed(3)[off+uu], -1.0f, tgn);
            PipeBarrier<PIPE_ALL>();
        }
    }
    // ---- 8) 每段只对自己的查询复核(候选基址 = off4[k]) ----
    for (int k=0; k<4; ++k) {
        if (qn4[k] <= 0) { continue; }
        RadiusCellExactFast<DD>(a, u, epoch, first+qs4[k], qn4[k], cnt4[k], off4[k]);
    }
    return true;
}

"""
s = s.replace(ANCHOR, HELPER + ANCHOR)

# ---------- B: 调用点 ----------
OLD_B = """            if (fastOk && cleanSinglePass) {
                RadiusCellExactFast<DD>(a,u,epoch,first,nq,used);
                writtenAll = true;
                used=0;"""
NEW_B = """            if (fastOk && cleanSinglePass) {
                // [v2402] 先试"候选表空间四分"; 不满足条件(DD!=3 / 段太少 / 工程量不足 / 容量不足)时原路单表不变
                if (!RadiusCellExact4<DD>(a,u,epoch,first,nq,used)) {
                    RadiusCellExactFast<DD>(a,u,epoch,first,nq,used,0);
                }
                writtenAll = true;
                used=0;"""
assert s.count(OLD_B) == 1, s.count(OLD_B)
s = s.replace(OLD_B, NEW_B)

# 其余(若有)裸调用补 ,0
left = [m.start() for m in re.finditer(r'RadiusCellExactFast<DD>\(a,u,epoch,first,nq,used\)', s)]
print('remaining bare calls:', len(left))
for c in left:
    s = s[:c] + 'RadiusCellExactFast<DD>(a,u,epoch,first,nq,used,0)' + s[c+len('RadiusCellExactFast<DD>(a,u,epoch,first,nq,used)'):]

assert '\r' not in s
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
b = io.open(P, 'rb').read()
print('after bytes', len(b), 'CRLF', b.count(b'\r\n'))
print('after md5', hashlib.md5(b).hexdigest())
print('ExactFast sig with cbase:', s.count('int used, int cbase)'))
print('Exact4 calls:', s.count('RadiusCellExact4<DD>'))
