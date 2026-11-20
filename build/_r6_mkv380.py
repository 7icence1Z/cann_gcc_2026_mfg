# -*- coding: utf-8 -*-
"""v380-p6lazy = v379-p6gate + 「惰性铺底」（唯一变量：-1 模板何时/铺多少）。

为什么必须改（不是优化，是拆掉 v378 的死因）：
  判题机第 164 炮判下来的替代解释是「体积税的真名 = 每核每次启动都要执行的固定标量活」，
  其中被点名的正是 `for (t < 2048) tb.SetValue(t, -1)`（本机 11.6 µs/核；按需收缩后 +0.76）。
  v379 的后缀臂把它原封不动搬到收尾段：`p6Dma ⇒ for (t < kk) SetValue(t,-1)`。
  ⇒ **K ∈ [64,2048] 的格子（c3/c4/c5）每核都要付这一笔**，而 c4/c5 空槽恒 0（`gap<=0 ⇒ continue`）
    ⇒ 它们付了一笔 100% 无用、且判题机已用 8 格实测判死的固定开销。
  ⇒ v380 把它改成「按需增长」：`len`（本次 DMA 真正会读的长度）超过水位才补铺，每槽一生只写一次；
    空槽为 0 的格子一次都不写（水位恒 0）。

严格只改这一处（其余逐字节同 v379）：
  A. `for (t < kk) SetValue` 整段移入按需分支（并改为从水位 `p6fill` 长到 `len`）。
  B. 收尾的 `SetFlag/WaitFlag<MTE3_S>` 由 `if (p6Dma)` 改为 `if (p6fill > 0)`（没铺过就不发事件）。
"""
import io
import os
import shutil

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v379-p6gate')
DST = os.path.join(ROOT, 'ops', 'radius', 'v380-p6lazy')

A_OLD = """            const uint64_t pb0 = reinterpret_cast<uint64_t>(a.o0);
            if (p6Dma) {
                for (int64_t t = 0; t < kk; ++t) { tb2.SetValue((uint32_t)t, (int64_t)-1); }
                gb0.SetGlobalBuffer(a.o0);
                gb1.SetGlobalBuffer(a.o1);
                SetFlag<HardEvent::S_MTE3>(0);
                WaitFlag<HardEvent::S_MTE3>(0);
            }
"""
A_NEW = """            const uint64_t pb0 = reinterpret_cast<uint64_t>(a.o0);
            // [v380 · 惰性铺底] 水位 = 已铺 -1 的槽数（只增不减）。v378/v379 在这里**每核无条件**铺
            //   `for (t < kk)` 个槽（kk 最大 2048）—— 判题机第 164 炮已把这一笔点名为「固定标量活」，
            //   本机 11.6 µs/核；而 c4/c5 的 `qct` 恒满（gap<=0 直接 continue）⇒ 它们付的是 100% 无用功。
            //   ⇒ 改成「只有真的要发 DMA、且本次长度超过水位时才补铺」，每槽一生只写一次。
            int64_t p6fill = 0;
            if (p6Dma) {
                gb0.SetGlobalBuffer(a.o0);
                gb1.SetGlobalBuffer(a.o1);
            }
"""
B_OLD = """                    if (len >= 8) {                          // 网格内 ≥1 个 64 B 块才值得发
                        for (int64_t c = sbeg; c < hd; ++c) { RadiusPut(a.o0, a.o1, c, -1, -1, a0, b0, a1, b1); }
"""
B_NEW = """                    if (len >= 8) {                          // 网格内 ≥1 个 64 B 块才值得发
                        // [v380] 本次 DMA 只读 `tb2[0..len)`（blockLen = len*8）⇒ 只需铺到 len，不必到 kk。
                        if (len > p6fill) {
                            for (int64_t t = p6fill; t < len; ++t) { tb2.SetValue((uint32_t)t, (int64_t)-1); }
                            p6fill = len;
                            SetFlag<HardEvent::S_MTE3>(0);
                            WaitFlag<HardEvent::S_MTE3>(0);
                        }
                        for (int64_t c = sbeg; c < hd; ++c) { RadiusPut(a.o0, a.o1, c, -1, -1, a0, b0, a1, b1); }
"""
C_OLD = """            if (p6Dma) {
                SetFlag<HardEvent::MTE3_S>(0);
                WaitFlag<HardEvent::MTE3_S>(0);
            }
"""
C_NEW = """            if (p6fill > 0) {                        // [v380] 没铺过模板就没发过 S_MTE3，这里也不许等
                SetFlag<HardEvent::MTE3_S>(0);
                WaitFlag<HardEvent::MTE3_S>(0);
            }
"""

def main():
    src_k = os.path.join(SRC, 'op_kernel', 'radius.cpp')
    txt = io.open(src_k, encoding='utf-8', newline='').read()
    assert '\r' not in txt, 'source has CR'
    for old, new, tag in ((A_OLD, A_NEW, 'A'), (B_OLD, B_NEW, 'B'), (C_OLD, C_NEW, 'C')):
        n = txt.count(old)
        assert n == 1, 'patch %s matched %d times' % (tag, n)
        txt = txt.replace(old, new)
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    out_k = os.path.join(DST, 'op_kernel', 'radius.cpp')
    with io.open(out_k, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    # 逐字节自检：只允许出现上面三处差异
    for rel in ('CMakeLists.txt', 'op_host/CMakeLists.txt', 'op_host/radius.cpp',
                'op_kernel/CMakeLists.txt', 'op_kernel/radius_tiling.h',
                'op_kernel/tiling_key_radius.h'):
        a = io.open(os.path.join(SRC, rel), 'rb').read()
        b = io.open(os.path.join(DST, rel), 'rb').read()
        assert a == b, rel
    old_n = len(io.open(src_k, 'rb').read())
    new_n = len(io.open(out_k, 'rb').read())
    print('ok %d -> %d B (delta %+.2f KB)' % (old_n, new_n, (new_n - old_n) / 1024.0))

if __name__ == '__main__':
    main()
