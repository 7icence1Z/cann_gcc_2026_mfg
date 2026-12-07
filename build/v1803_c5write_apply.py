# -*- coding: utf-8 -*-
"""[v1803-c5write] 写乒乓：两套整行缓冲 + 两个 MTE3_V flag id，组尾不再硬排空。
唯一机制变量 = `RadiusCellExact` 的组尾落盘同步。解交错、候选集、路由一律不碰。

用法：python -X utf8 -B build/v1803_c5write_apply.py ops/radius/v1803-c5write
"""
import io
import sys

SRC = r'ops/radius/v1791-small-direct-gm/op_kernel/radius.cpp'
DST = sys.argv[1] + r'/op_kernel/radius.cpp'

base = io.open(SRC, encoding='utf-8', newline='').read()
cur = io.open(DST, encoding='utf-8', newline='').read()
assert cur == base, '副本与基线不一致，先重拷'

# ---------------- 补丁 1：第二套整行缓冲（落 plane(2) 的 8 KiB 死区） ----------------
A1 = """    LocalTensor<int64_t> o0tie{TPosition::VECCALC, 24*1024, 512};
    LocalTensor<int64_t> o1tie{TPosition::VECCALC, 28*1024, 512};
"""
B1 = """    LocalTensor<int64_t> o0tie{TPosition::VECCALC, 24*1024, 512};
    LocalTensor<int64_t> o1tie{TPosition::VECCALC, 28*1024, 512};
    // [v1803 · 本包唯一机制变量] 写乒乓的**第二套**整行缓冲：落 `plane(2)` 的 8 KiB 死区
    //   `[32768, 40960)`。Exact 期间 `plane(2)` 完全不参与距离计算/压实（候选集在 packed(d)），
    //   而下一块 slab 的 `RadiusCellLoad` 会整块重写它 ⇒ 与 `packed(0)`（从 40960 起）不重叠。
    LocalTensor<int64_t> o0tie2{TPosition::VECCALC, 32*1024, 512};
    LocalTensor<int64_t> o1tie2{TPosition::VECCALC, 36*1024, 512};
"""
assert cur.count(A1) == 1
cur = cur.replace(A1, B1)

A1b = """static_assert(24*1024+4096+4096 <= 32*1024, "v1720 qtile tiles inside the dead plane(1) slab");
"""
B1b = """static_assert(24*1024+4096+4096 <= 32*1024, "v1720 qtile tiles inside the dead plane(1) slab");
static_assert(32*1024+4096+4096 <= 40*1024, "v1803 ping-pong tiles inside the dead plane(2) slab");
"""
assert cur.count(A1b) == 1
cur = cur.replace(A1b, B1b)

# ---------------- 补丁 2：组尾落盘改乒乓 ----------------
A2 = """        if (hitCnt > 0) {
            const int tot = rem * kk;
            PipeBarrier<PIPE_ALL>();
            Cast(u.o0tie, u.i32tie, RoundMode::CAST_NONE, tot);
            PipeBarrier<PIPE_V>();
            Cast(u.cvtie, u.idtie, RoundMode::CAST_ROUND, tot);
            PipeBarrier<PIPE_V>();
            Cast(u.o1tie, u.cvtie, RoundMode::CAST_NONE, tot);
            PipeBarrier<PIPE_ALL>();
            for (int h = 0; h < hitCnt; ++h) {
                const int hqq = hitQq[h];
                const int64_t hi = hitI[h];
                GlobalTensor<int64_t> g0;
                GlobalTensor<int64_t> g1;
                g0.SetGlobalBuffer(&a.o0[hi * a.k]);
                g1.SetGlobalBuffer(&a.o1[hi * a.k]);
                DataCopyPad(g0, u.o0tie[hqq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});
                DataCopyPad(g1, u.o1tie[hqq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});
            }
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
"""
B2 = """        if (hitCnt > 0) {
            const int tot = rem * kk;
            // [v1803 · 本包唯一机制变量] 写乒乓：两套整行缓冲 + 两个 flag id，**只在覆盖本套缓冲之前**
            //   等一次「这套缓冲上一次的 DMA 已排空」，组尾不再硬排空 ⇒ 相邻两组的 UB→GM 行写
            //   与下一组的向量算术重叠。语义（写哪些行、写什么值、顺序）与 v1791 逐字节相同：
            //   唯一的区别是「什么时候等」，不是「等不等」——函数出口有兜底排空（见 `wmask`）。
            const int gid = (q0 >> 3) & 1;
            auto o0t = gid ? u.o0tie2 : u.o0tie;
            auto o1t = gid ? u.o1tie2 : u.o1tie;
            if (q0 >= 16) { WaitFlag<HardEvent::MTE3_V>(gid); }
            PipeBarrier<PIPE_ALL>();
            Cast(o0t, u.i32tie, RoundMode::CAST_NONE, tot);
            PipeBarrier<PIPE_V>();
            Cast(u.cvtie, u.idtie, RoundMode::CAST_ROUND, tot);
            PipeBarrier<PIPE_V>();
            Cast(o1t, u.cvtie, RoundMode::CAST_NONE, tot);
            PipeBarrier<PIPE_ALL>();
            for (int h = 0; h < hitCnt; ++h) {
                const int hqq = hitQq[h];
                const int64_t hi = hitI[h];
                GlobalTensor<int64_t> g0;
                GlobalTensor<int64_t> g1;
                g0.SetGlobalBuffer(&a.o0[hi * a.k]);
                g1.SetGlobalBuffer(&a.o1[hi * a.k]);
                DataCopyPad(g0, o0t[hqq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});
                DataCopyPad(g1, o1t[hqq * kk], {1, (uint32_t)(kk * 8), 0, 0, 0});
            }
            SetFlag<HardEvent::MTE3_V>(gid);
            wmask |= (gid == 0) ? 1 : 2;
        }
"""
assert cur.count(A2) == 1
cur = cur.replace(A2, B2)

# ---------------- 补丁 3：wmask 记账 + 函数出口兜底排空 ----------------
A3 = """    const bool canTile = (kk > 0 && kk <= 64 && (kk & 7) == 0);
    for (int q0 = 0; q0 < nq; q0 += 8) {
"""
B3 = """    const bool canTile = (kk > 0 && kk <= 64 && (kk & 7) == 0);
    // [v1803] 本调用内哪些 flag id 发过 SetFlag（1 = id0，2 = id1）⇒ 出口只等发过的那几个，
    //   保证 SetFlag/WaitFlag 一一配对，不会把"已置位未消费"的 flag 留给下一次调用。
    int wmask = 0;
    for (int q0 = 0; q0 < nq; q0 += 8) {
"""
assert cur.count(A3) == 1
cur = cur.replace(A3, B3)

A4 = """    }
    return pending;
}

template<int DD, bool FP16>
__aicore__ inline void RadiusCellGroup("""
B4 = """    }
    // [v1803] 兜底排空：本调用期间发过的每个 flag id 各等一次，保证 UB→GM 的行写全部落地
    //   （v1791 是每组尾等一次；这里退化成每次调用等 ≤2 次，且都落在调用出口 ⇒ 组间可重叠）。
    if (wmask & 1) { WaitFlag<HardEvent::MTE3_V>(0); }
    if (wmask & 2) { WaitFlag<HardEvent::MTE3_V>(1); }
    return pending;
}

template<int DD, bool FP16>
__aicore__ inline void RadiusCellGroup("""
assert cur.count(A4) == 1
cur = cur.replace(A4, B4)

io.open(DST, 'w', encoding='utf-8', newline='\n').write(cur)
print('patched %s : chars %d -> %d (delta +%d)' % (DST, len(base), len(cur), len(cur) - len(base)))
