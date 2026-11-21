# -*- coding: utf-8 -*-
"""v464-burstgrid 生成器：把 v372-burstsink 的**真机验过的**写端攒批原语
(`LocalTensor<int64_t>` -> `GlobalTensor<int64_t>` 的 DataCopyPad，配 int64 标量 SetValue)
接到向量臂 `RadiusGridScan` 的两处写点（命中环 + 空槽收尾），按 query-chunk 一次 flush。

唯一变量：`RadiusGridScan` 内的写端落点（GM 标量写 -> UB 攒批 + chunk DMA）。
不改：路由、扫描、掩码、压实、造表、tiling、host、dtype 派发。
"""
import io
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(ROOT, '..', 'ops', 'radius', 'v431-pairnb')
DST = os.path.join(ROOT, '..', 'ops', 'radius', 'v464-burstgrid')

SINK = r'''
// ===================== [v464 · 本包唯一变量] 写端攒批：槽值先进 UB，再按 chunk 一次 DataCopyPad =====================
// 原语形态**逐字来自第 162 炮 `v372-burstsink`**（真机 8/8 Pass）：`LocalTensor<int64_t>` 的单槽
// `SetValue`，加上 `DataCopyPad(GlobalTensor<int64_t>[slot], LocalTensor<int64_t>, cp)`。
// 那一发已经证明「2 次 DMA 换掉 2*ns 次 GM 标量写」在真机上是**正收益**：
//   c2（每核 1 条查询 × K=32 = 32 槽）读 20.353 -> 19.433 一类（AGENTS：c2 唯一受影响的格子，−0.92 µs）。
// 本包只做一件事：把这个写法从「多批格 c2」接到**向量臂 `RadiusGridScan`** 上，并且按 query-chunk 攒。
// 依据（`build/research/c3/REPORT.md` §3，逐行反解）：c3 每核 1936 槽 = 70.4 cyc/槽的预算里，
//   **写端 35.6–37.9 cyc/槽（51–54%）**是唯一的大项；本轮 `v462-probe-nohit` 是它的直接测量。
// 账单（c3，每核 1920 槽）：标量 1920*2 次 GM 写 ≈ 3840*19 cyc ≈ 40 µs
//   -> UB `SetValue` 3840 次（4.9~5.3 ns/次，ENTRY_DECOMP §2 与 v429 造表斜率）≈ 20 µs + 2 次 DMA（v372 反解 ~0.4 µs）
//   => 预期省 ~18~28 µs（c3 75.600 的 24~37%）。判据写在 NOTES.md §4。
// 安全边界（全部 fail-closed，任一条不满足就逐槽回 `RadiusPut` 原路，行为与 v431 逐字节相同）：
//   ① 本 chunk 的槽数 <= WSLOT（UB 容量）；② 起点/长度都是 32 B 整数倍（v382/v383 的教训：UB 源基址必须 32 B 对齐）；
//   ③ 本核**完整拥有**这段槽（a0/b0/a1/b1 全包住）—— 与 v372 同一条守卫，消掉跨核写同一 32 B 块的窗口。
struct RadiusGridSink {
    LocalTensor<int64_t> u0;
    LocalTensor<int64_t> u1;
    int64_t ubase;
    bool    burst;
    __aicore__ inline void Put(int64_t s, int64_t vi, int64_t vj) {
        const uint32_t t = (uint32_t)(s - ubase);
        u0.SetValue(t, vi);
        u1.SetValue(t, vj);
    }
};

// 写点派发：burst 时进 UB，否则逐字回 v431 的两条条件标量写。
template <typename ARGS>
__aicore__ inline void RadiusPut2(RadiusGridSink &sk, const ARGS &a, int64_t s, int64_t vi, int64_t vj,
                                  int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
    if (sk.burst) {
        sk.Put(s, vi, vj);
        return;
    }
    RadiusPut(a.o0, a.o1, s, vi, vj, a0, b0, a1, b1);
}
'''

FLUSH = r'''
        // ---- [v464] chunk 攒批落 GM：两行各一次 DataCopyPad（块内切片上限 WCHUNK 槽）----
        if (sk.burst) {
            SetFlag<HardEvent::S_MTE3>(0);      // 标量写 UB 完成 -> MTE3 可读（v372 同位同形）
            WaitFlag<HardEvent::S_MTE3>(0);
            GlobalTensor<int64_t> gw0;
            GlobalTensor<int64_t> gw1;
            gw0.SetGlobalBuffer(a.o0);
            gw1.SetGlobalBuffer(a.o1);
            for (int64_t f = 0; f < nslot; f += (int64_t)WCHUNK) {
                const int64_t rem = nslot - f;
                const int64_t len = (rem < (int64_t)WCHUNK) ? rem : (int64_t)WCHUNK;
                DataCopyExtParams cp;
                cp.blockCount = (uint16_t)1u;
                cp.blockLen   = (uint32_t)(len * 8);
                cp.srcStride  = 0u;
                cp.dstStride  = 0u;
                cp.rsv        = 0u;
                LocalTensor<int64_t> v0(TPosition::VECCALC, (uint32_t)(oW0 + (uint32_t)(f * 8)), (uint32_t)len);
                LocalTensor<int64_t> v1(TPosition::VECCALC, (uint32_t)(oW1 + (uint32_t)(f * 8)), (uint32_t)len);
                DataCopyPad(gw0[sbase + f], v0, cp);
                DataCopyPad(gw1[sbase + f], v1, cp);
            }
            SetFlag<HardEvent::MTE3_S>(0);      // DMA 读完 UB -> 下一个 chunk 的标量写可以开始
            WaitFlag<HardEvent::MTE3_S>(0);
        }
'''

SETUP = r'''        // ---- [v464] 本 chunk 的攒批缓冲（布局见函数头的 oW0/oW1/wOK）----
        const int64_t sbase = qbase * kk;
        const int64_t nslot = nq * kk;
        //   守卫四条（全部 fail-closed，任一条不满足就逐槽回 `RadiusPut`，行为与 v431 逐字节相同）：
        //   ① 槽数放得进 UB（wOK 是缓冲本身的静态闸）；② 本核**完整拥有**这段槽（v372 同形区间包含）；
        //   ③ 起点/长度都是 32 B 整数倍（相对 o0 的偏移）；④ **GM 基址本身** 32 B 对齐。
        //   ③④ 合起来才是 v382/v383/v384 那三次翻车缺的那一半：它们只算了相对偏移，
        //   而 UB 源基址 `oW0` 由 `(ubEnd+63)&~63` 给出，恒 64 B 对齐，不再出现 `lo4-s` 那种槽偏移。
        bool bs = wOK && (nslot <= (int64_t)WSLOT) && (a0 <= sbase) && (b0 >= sbase + nslot) &&
                  (a1 <= sbase) && (b1 >= sbase + nslot) && (((sbase * 8) & 31) == 0) &&
                  (((nslot * 8) & 31) == 0) &&
                  ((reinterpret_cast<uint64_t>(a.o0) & 31u) == 0);
        RadiusGridSink sk;
        sk.u0 = LocalTensor<int64_t>(TPosition::VECCALC, oW0, (uint32_t)WSLOT);
        sk.u1 = LocalTensor<int64_t>(TPosition::VECCALC, oW1, (uint32_t)WSLOT);
        sk.ubase = sbase;
        sk.burst = bs;
'''

LAYOUT = r'''    // ---- [v464] 写端攒批缓冲：两行各 WSLOT 个 int64 槽（只能排在 ubEnd 之后，既有偏移一个不动）----
    //   WSLOT=4096 => 32768 B/行、65536 B 合计；c5/c7 的 ubEnd=104768 是最大的一个
    //   => 104768 + 65536 = 170304 B < 188 KiB 静态闸 ⇒ 八格都放得下（wOK 仍逐格复核）。
    //   为什么 4096：c3 每核 nq=30~31 条查询 x K=64 = 1984 槽；留到 64 条查询的余量，
    //   这样即使 m(c3) 的估计（1210）偏小 2 倍也不会掉出快路（掉出去就整包退化成 no-op）。
'''

OLD_UBEND = '''    const uint32_t ubEnd = cur;
'''
NEW_UBEND = r'''    const uint32_t ubEnd = cur;
    enum { WSLOT = 4096 };                              // 每行攒批槽数（int64）
    enum { WCHUNK = 4096 };                             // 单次 DataCopyPad 的槽数上限（=WSLOT ⇒ 恒一次）
    const uint32_t oW0 = (ubEnd + 63u) & ~63u;
    const uint32_t oW1 = oW0 + (uint32_t)(WSLOT * 8);
    const uint32_t wEnd = oW1 + (uint32_t)(WSLOT * 8);
'''

OLD_GATE = '''    if (ubEnd > (188u * 1024u)) { return false; }
'''
NEW_GATE = '''    if (ubEnd > (188u * 1024u)) { return false; }
    // [v464] 攒批缓冲的静态闸：放不下就**只关掉攒批**（绝不因为缓冲而把整条向量臂关掉）
    const bool wOK = (wEnd <= (188u * 1024u));
    (void)wOK;
'''


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(BASE, DST)
    p = os.path.join(DST, 'op_kernel', 'radius.cpp')
    s = io.open(p, encoding='utf-8', newline='').read()

    def rep(old, new, tag):
        n = s.count(old)
        if n != 1:
            sys.exit('ANCHOR FAIL %s: count=%d' % (tag, n))
        return s.replace(old, new, 1)

    # 1) 结构体 + 派发函数：放在 RadiusGridScan 之前（GrdChunk 模板之后）
    anchor = '// [v361] `FP16` 是编译期常量：块载入那一段按它二选一，其余逐字同 fp32 版。'
    s = rep(anchor, SINK.strip('\n') + '\n\n' + anchor, 'sink')

    # 2) UB 布局：ubEnd 之后追加两行缓冲
    s = rep(OLD_UBEND, NEW_UBEND, 'ubend')

    # 3) 静态闸
    s = rep(OLD_GATE, NEW_GATE, 'gate')

    # 4) chunk 开头建 sink
    old4 = '''        const int64_t nq = ((qs1 - qbase) < QM) ? (qs1 - qbase) : QM;
        int64_t remain = 0;'''
    new4 = '''        const int64_t nq = ((qs1 - qbase) < QM) ? (qs1 - qbase) : QM;
''' + SETUP + '''        int64_t remain = 0;'''
    s = rep(old4, new4, 'setup')

    # 5) 两处写点改派发
    old5a = '                        RadiusPut(a.o0, a.o1, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);'
    new5a = '                        RadiusPut2(sk, a, (qbase + q) * kk + cntq, qbase + q, g, a0, b0, a1, b1);'
    s = rep(old5a, new5a, 'hit')

    old5b = '''            for (int64_t c = cs; c < kk; ++c) {
                RadiusPut(a.o0, a.o1, i * kk + c, -1, -1, a0, b0, a1, b1);
            }
        }
    }
    return true;'''
    new5b = '''            for (int64_t c = cs; c < kk; ++c) {
                RadiusPut2(sk, a, i * kk + c, -1, -1, a0, b0, a1, b1);
            }
        }
''' + FLUSH + '''    }
    return true;'''
    s = rep(old5b, new5b, 'fill+flush')

    io.open(p, 'w', encoding='utf-8', newline='').write(s)
    print('wrote', p, len(s), 'bytes')

    # 布局注释插到 ubEnd 前
    s2 = io.open(p, encoding='utf-8', newline='').read()
    s2 = s2.replace('    // ---- [v464] 写端攒批缓冲', LAYOUT + '    // ---- [v464] 写端攒批缓冲', 1)
    io.open(p, 'w', encoding='utf-8', newline='').write(s2)

    import hashlib
    d = hashlib.md5(io.open(p, 'rb').read()).hexdigest().upper()
    print('kernel md5', d, os.path.getsize(p))


if __name__ == '__main__':
    main()
