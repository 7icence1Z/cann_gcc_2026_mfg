# -*- coding: utf-8 -*-
"""生成 `v876-cap2kpair`：capacity=2048 下「两条查询链全长交叠」的机制发。

血统 = `v875-lay3072`（133 229 B，md5 1BE95597AA323D4A9B4D25BDF929A555，已在真机 8/8 Pass）。
本发**只改精确复核内层**，`slab/packet/capacity` 与既有地址一律不动：

  ① `RadiusCellUB` 新增三块缓冲（v875 已占位 dist2/term2，本发复用其地址）：
       mask2 @ 152K+256  256 B   （mask 之后、cut(0) 之前的空位）
       hits2 @ 182272    8 KiB   （counts 末端之后的顶端空区；178432 会压 ys/counts，不可用）
  ② 把 gather 之后的整段写回搬进 `RadiusCellOne`（真函数，不许 lambda）。
  ③ `RadiusCellExact` 外层 q 步长 2：q 走 dist/term、qb 走 dist2/term2，
     两条独立链的 Add/Mul 相邻发，只在依赖的下一条前插 PipeBarrier<PIPE_V>()。

NOTES.md 是读数报告（md5 / 门禁），不由本生成器重写；重放本脚本只重放**代码**。
"""
import hashlib
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / 'ops' / 'radius' / 'v875-lay3072'
DST = ROOT / 'ops' / 'radius' / 'v876-cap2kpair'

# ---------------------------------------------------------------- 锚点 1：缓冲
A1_OLD = '    LocalTensor<float> term2{TPosition::VECCALC, 32*1024, capacity};'
A1_NEW = (A1_OLD + '\n'
          '    // [v876] 第二个掩码紧接 mask：mask 占 152K..152K+256，cut(0) 从 152K+512 起，\n'
          '    //   中间正好 256 B（capacity/8）。hits2 只能用 counts 末端 182272 之后的顶端空区\n'
          '    //   （10 240 B >= 8 KiB）；178432 会压到 ys(174080..180224)/counts(180224..182272)。\n'
          '    LocalTensor<uint8_t> mask2{TPosition::VECCALC, 152*1024+256, capacity/8};\n'
          '    LocalTensor<int32_t> hits2{TPosition::VECCALC, 170*1024+6144+512*4, capacity};')

# ---------------------------------------------------------------- 锚点 2：断言
A2_OLD = 'static_assert(170*1024+6144+512*4 <= 192512, "v875 ys/counts inside UB");'
A2_NEW = (A2_OLD + '\n'
          '// [v876] 新增缓冲的编译期定位（越界必须编译期炸，不许流到真机）：\n'
          '//   ① mask2 必须塞进 mask 末端与 cut(0) 之间的 256 B：\n'
          'static_assert(152*1024 + 2*(size_t)RadiusCellUB::capacity/8 <= 152*1024 + 512, "v876 mask2 before cut");\n'
          '//   ② hits2 起于 counts 末端、长 capacity*4 = 8 KiB，必须早于 UB 顶端 192512 B：\n'
          'static_assert(170*1024 + 6144 + 512*4 + (size_t)RadiusCellUB::capacity*4 <= 192512, "v876 hits2 in UB top");')

# ---------------------------------------------------------------- 锚点 3：内层
EX_HDR = 'template<int DD>\n__aicore__ inline int RadiusCellExact(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,'
GRP_HDR = 'template<int DD, bool FP16>\n__aicore__ inline void RadiusCellGroup(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,'

NEW_EXACT = r'''// [v876] 写回单元：父包 gather 之后到函数尾的整段（快路径 / 标量慢路径 / counts 收尾）
//   原样搬出并参数化 q/count/i/nh/hitsT ⇒ 两条查询各调一次。真函数，不许 lambda
//   （CANN 侧对 __aicore__ lambda 不可靠）。hitsT 必须是**本查询自己**的压实结果，不串用。
template<int DD>
__aicore__ inline int RadiusCellOne(const RadiusCoreArgs &a, RadiusCellUB &u, int q,
                                    int count, int64_t i, uint64_t nh,
                                    LocalTensor<int32_t> hitsT) {
    auto ids = hitsT.ReinterpretCast<float>();
    // [v809/v867] 本 packet 内就填满该行 ⇒ 整行两次 DMA 落盘；干跑校验压到 1(+6) 次标量读。
    //   性质 A：hits 按 lane 升序压实，填充槽在 [end,used) 表尾且已被踢出掩码 ⇒ 末位非负即前 kk 个非负。
    //   性质 B：id 严格升序 ⇒ id==i 至多一次 ⇒ 二分 log2(256) <= 8 次代替 kk 次。
    if (count == 0 && (int)nh >= (int)a.k && a.k <= 256) {
        const int kk = (int)a.k;
        __gm__ int64_t *p0 = &a.o0[i*a.k];
        __gm__ int64_t *p1 = &a.o1[i*a.k];
        int ok = ((((uint64_t)(uintptr_t)p0) & 31u) == 0u && (((uint64_t)(uintptr_t)p1) & 31u) == 0u) ? 1 : 0;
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
            u.counts.SetValue(q, kk);
            return 0;
        }
    }
    for (int j=0; j<(int)nh && count<a.k; ++j) {
        int id = (int)ids.GetValue(j);
        if (id<0 || (a.ignSame && id==i)) { continue; }
        a.o0[i*a.k+count] = i;
        a.o1[i*a.k+count] = id;
        ++count;
    }
    u.counts.SetValue(q,count);
    PipeBarrier<PIPE_ALL>();
    return count < a.k ? 1 : 0;
}

// [v876 · 唯一机制变量] 精确复核内层的两条查询链**全长交叠**：q 走 dist/term、qb 走 dist2/term2。
//   独立的两条 Add/Mul 相邻发、之间不插屏障；只在**依赖的下一条**之前插 PipeBarrier<PIPE_V>()
//   ⇒ 一条链等延迟时另一条已进流水，原版逐查询串行的空闲被填满（原版每条链 4~6 条指令、条条隔屏障）。
//   语义：每条查询的 hits 都是 [0,used) 的 lane 升序压实 ⇒ 单次写回就保住 first-K 扫描序；
//   两条查询写**不同输出行**（i 互异）⇒ 查询之间的先后不影响各自扫描序。pending 按查询独立累加。
template<int DD>
__aicore__ inline int RadiusCellExact(const RadiusCoreArgs &a, RadiusCellUB &u, int64_t epoch,
                                      int first, int nq, int used) {
    const int al = (used+63)&~63;
    int pending = 0;
    for (int q=0; q<nq; q+=2) {
        const int qb = (q+1<nq) ? q+1 : q;
        const bool da = (u.counts.GetValue(q) != a.k);
        const bool db = (qb != q) && (u.counts.GetValue(qb) != a.k);
        if (!da && !db) { continue; }
        const int64_t ia = epoch + u.rows.GetValue(first+q);
        const int64_t ib = epoch + u.rows.GetValue(first+qb);
        for (int d=0; d<DD; ++d) {
            auto va = d ? u.term : u.dist;
            auto vb = d ? u.term2 : u.dist2;
            if (da) { Adds(va,u.packed(d),-u.ys.GetValue(d*512+q),al); }
            if (db) { Adds(vb,u.packed(d),-u.ys.GetValue(d*512+qb),al); }
            PipeBarrier<PIPE_V>();
            if (da) { Mul(va,va,va,al); }
            if (db) { Mul(vb,vb,vb,al); }
            PipeBarrier<PIPE_V>();
            if (d) {
                if (da) { Add(u.dist,u.dist,va,al); }
                if (db) { Add(u.dist2,u.dist2,vb,al); }
                PipeBarrier<PIPE_V>();
            }
        }
        uint64_t nh=0, nh2=0;
        if (da) { CompareScalar(u.mask, u.dist, a.r2, CMPMODE::LE, al); }
        if (db) { CompareScalar(u.mask2, u.dist2, a.r2, CMPMODE::LE, al); }
        PipeBarrier<PIPE_V>();
        if (da) { GatherMask(u.hits, u.packed(3).ReinterpretCast<int32_t>(),
                             u.mask.ReinterpretCast<uint32_t>(), true,(uint32_t)used,{1,1,0,0},nh); }
        if (db) { GatherMask(u.hits2, u.packed(3).ReinterpretCast<int32_t>(),
                             u.mask2.ReinterpretCast<uint32_t>(), true,(uint32_t)used,{1,1,0,0},nh2); }
        PipeBarrier<PIPE_ALL>();
        if (da) { pending += RadiusCellOne<DD>(a,u,q, u.counts.GetValue(q), ia, nh, u.hits); }
        if (db) { pending += RadiusCellOne<DD>(a,u,qb,u.counts.GetValue(qb),ib,nh2,u.hits2); }
    }
    return pending;
}

'''


def main():
    DST.mkdir(parents=True, exist_ok=True)
    for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        dst = DST / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SRC / rel, dst)

    t = (SRC / 'op_kernel' / 'radius.cpp').read_text(encoding='utf-8')

    assert t.count(A1_OLD) == 1, 'anchor1 %d' % t.count(A1_OLD)
    t = t.replace(A1_OLD, A1_NEW)

    assert t.count(A2_OLD) == 1, 'anchor2 %d' % t.count(A2_OLD)
    t = t.replace(A2_OLD, A2_NEW)

    assert t.count(EX_HDR) == 1, 'anchor3a %d' % t.count(EX_HDR)
    assert t.count(GRP_HDR) == 1, 'anchor3b %d' % t.count(GRP_HDR)
    a = t.index(EX_HDR)
    b = t.index(GRP_HDR)
    assert a < b, 'exact block order'
    t = t[:a] + NEW_EXACT + t[b:]

    # ---- 字节税：删/压缩与本发无关的旧注释（只动注释，不动一个 token）----
    trims = [
        # S1 v875 的容量推导长注释（本包 NOTES 里已有完整版）
        ('    // [v875 · 唯一变量] slab 2048 -> 1024 且 packet 2048 -> 1024（capacity 4096 -> 2048）。\n'
         '    //   容量上限是**算出来的、不是挑的**：第二发要在同一个精确复核循环里同时跑两条查询链，\n'
         '    //   需要 dist/term/dist2/term2/hits 共 5 块 capacity 大小 + 掩码：\n'
         '    //       5*capacity*4 + capacity/8 <= 48 KiB（104K..152K 那条窗口）⇒ capacity <= 2442 ⇒ 取 2048。\n'
         '    //   而 capacity = packet + slab ⇒ 只能 packet = slab = 1024。\n'
         '    //   代价（本发就是来量它的）：每格精确复核调用次数 ≈ n*rho/packet 翻倍。\n',
         '    // [v875] capacity 4096 -> 2048：五块 8 KiB 缓冲 + 掩码塞进 104K..152K 的 48 KiB。\n'),
        # S2 v809 写回缓冲注释
        ('    // [v809] 整行写回缓冲：**放在 u.plane(0) 的 8 KiB 死区里**（Exact 期间 plane/raw 都不在用，\n'
         '    //   下一块 slab 会整块重写）⇒ UB 末端一字节不增，与 v735 布局逐字节相同。\n'
         '    //   `Duplicate<int64_t>` 真机不支持（见 v580 NOTES）⇒ 走 int32 中转 + `Cast<int64_t,int32_t>`。\n',
         '    // [v809] 整行写回缓冲落在 plane(0) 死区；`Duplicate<int64_t>` 不支持 ⇒ int32 中转 + Cast。\n'),
        # S3 v875 预置缓冲注释
        ('    // [v875 · 预置给第二发] 第二条查询链的 dist/term，精确复核期间 plane(1)+plane(2) 整段是死区\n'
         '    //   （slab=1024 ⇒ plane 只用前 4 KiB，但 plane 跨步恒为 8 KiB，与 slab 无关）⇒ 24K..40K 恰好\n'
         '    //   装下 2 x 8 KiB。本发只声明、不读写 ⇒ 与 v870 输出逐字节同义。\n',
         '    // [v875] 第二组链缓冲：Exact 期间 plane(1)+plane(2) 是死区，24K..40K 恰装 2 x 8 KiB。\n'),
        # S4 v875 断言链的 5 行注释压成 1 行，并删掉与 L1455 完全重复的第 ④ 条断言
        ('// [v875] 容量上限的完整证明链（越界必须**编译期**炸，不许流到真机）：\n',
         '// [v875] 容量/死区/顶端边界（越界编译期炸）：\n'),
        ('//   ① 五条 capacity 缓冲 + 掩码必须塞进 104K..152K 那条窗口（48 KiB）：\n', ''),
        ('//   ② dist2/term2 落进 plane(1)+plane(2) 死区（24K..40K = 16 KiB，恰好 2 x 8 KiB）：\n', ''),
        ('//   ③ 与活缓冲不重叠：死区末端必须早于 dist 起点 104K：\n', ''),
        ('//   ④ ys/counts 的末端（182272 B）必须早于 UB 顶端 192512 B：\n', ''),
        ('static_assert(170*1024+6144+512*4 <= 192512, "v875 ys/counts inside UB");\n', ''),
        # S5 v727 64 位掩码长注释
        ('        //   [v727 · 本包唯一变量] 掩码合并改走 **64 位字**：`LocalTensor<int64_t>::GetValue`\n'
         '        //   真机已验证（§0.7.7，v658-mk64 8/8 Pass）⇒ 一次读 64 lane，替掉两次 32 lane 读，\n'
         '        //   这段标量 V→S 读取次数**减半**。掩码 LSB-first（§0.7.4 已证）⇒ 64 位字低半 =\n'
         '        //   lane 64w..64w+31（`cut(2w)`）、高半 = lane 64w+32..64w+63（`cut(2w+1)`），小端下逐位等价。\n',
         '        //   [v727] 掩码合并走 64 位字（真机已验证 §0.7.7；掩码 LSB-first §0.7.4）。\n'),
        # S6 本包 mask2/hits2 注释压成 2 行
        ('    // [v876] 第二个掩码紧接 mask：mask 占 152K..152K+256，cut(0) 从 152K+512 起，\n'
         '    //   中间正好 256 B（capacity/8）。hits2 只能用 counts 末端 182272 之后的顶端空区\n'
         '    //   （10 240 B >= 8 KiB）；178432 会压到 ys(174080..180224)/counts(180224..182272)。\n',
         '    // [v876] mask2 紧接 mask（256 B，cut(0) 前）；hits2 用 counts 后的顶端空区 182272..190464\n'
         '    //   （178432 会压到 ys/counts，不能用）。\n'),
    ]
    for old, new in trims:
        assert t.count(old) == 1, 'trim %r: %d' % (old[:40], t.count(old))
        t = t.replace(old, new)

    kp = DST / 'op_kernel' / 'radius.cpp'
    kp.write_text(t, encoding='utf-8', newline='\n')

    raw = kp.read_bytes()
    base = (ROOT / 'ops' / 'radius' / 'v848-clamp-gridpair' / 'op_kernel' / 'radius.cpp').stat().st_size
    src = (SRC / 'op_kernel' / 'radius.cpp').stat().st_size
    print('v848 基线 %d | 父包 v875 %d | 本包 %d | 净 %+d B | 相对父包 %+d B'
          % (base, src, len(raw), len(raw) - base, len(raw) - src))
    print('CRLF %d | md5 %s' % (raw.count(b'\r\n'), hashlib.md5(raw).hexdigest().upper()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
