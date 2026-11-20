# -*- coding: utf-8 -*-
"""v379-p6gate：把空槽收尾的门从「容量 kk<64」放宽成「填充率 gap>=P6_GAP」。
   kk<64 的旧路径逐字节沿用 v378-p6tail（p6Dma 恒 false ⇒ 仍走原兜底循环）。
   文本改写一律走 Python（AGENTS §7 第 1 条）。"""
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "ops" / "radius" / "v378-p6tail"
DST = ROOT / "ops" / "radius" / "v379-p6gate"

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

p = DST / "op_kernel" / "radius.cpp"
s = p.read_bytes().decode("utf-8")
assert "\r\n" not in s
n0 = len(s.encode("utf-8"))

# ---- ① 加 P6_GAP 判据常量 ----
old1 = "enum { P6_TCH = 2048 };"
assert s.count(old1) == 1
s = s.replace(old1, """enum { P6_TCH = 2048 };
// [v379 · 填充率门] 每查询空槽数达到这个门槛才值得为它发 DMA。
//   净收益 = gap·C_SCALAR − (2·D_FIX + pad·C_SCALAR)，取 C_SCALAR = 35.5 cyc/(查询·槽)、
//   D_FIX ≈ 80 cyc/发、pad ≤ 6 槽 ⇒ gap > (160 + 213)/35.5 ≈ 10.5 ⇒ 取 11（向上圆整，留余量）。
//   ⇒ 盈亏平衡填充率 = (kk − 11)/kk：kk=64 → 82.8 %、kk=128 → 91.4 %。
//     填充率**高于**它（空槽 < 11）走标量更便宜；**低于**它（空槽 ≥ 11）铺底更便宜。
enum { P6_GAP = 11 };""")

# ---- ② 尾段换成「填充率门 + 每查询后缀 DMA」----
old2 = """        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----
        // [v375 · P6] 铺底已由 DMA 完成 ⇒ 这里只在门控/对齐不过时兜底（fail-closed，逐字节同基线）。
        if (p6Tail) for (int64_t q = 0; q < nq; ++q) {
            const int64_t i = qbase + q;
            const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
            for (int64_t c = cs; c < kk; ++c) {
                RadiusPut(a.o0, a.o1, i * kk + c, -1, -1, a0, b0, a1, b1);
            }
        }"""
assert s.count(old2) == 1
NEW = r"""        // ---- 空槽收尾：(-1,-1)（第 125 炮定案，v332 同口径）----
        // [v375 · P6] kk<64：铺底已由 DMA 完成 ⇒ 这里只在门控/对齐不过时兜底（fail-closed，逐字节同基线）。
        // [v379 · 填充率门] kk>=64：**不再按容量一刀切**。旧门 `kk<64` 的理由是「K>=64 = 命中稠密」，
        //   但真机反证：c3（fp16 D=2 K>=64）的空槽尾段实测 16.2 µs / 92.9 µs = **17.4 %** ⇒ 它是稀的。
        //   容量 K 与空槽数无关，空槽数只取决于**命中数** c_q ⇒ 门必须按填充率 c_q/kk 判。
        //   ⚠ 结构约束：填充率只有在**块扫描之后**才知道（`qct[q]`），而 v375 的「整段铺底」必须在扫描**之前**
        //     （否则会把刚写好的命中槽盖成 -1）⇒ 这里只能走**每查询后缀 DMA**：命中按扫描序占 [0,c_q)，
        //     空槽恰是后缀 [c_q, kk)（连续！）⇒ 只补后缀，永不双写命中槽。
        //     代价 = 每查询 2 发 DMA（两行各一，源共用同一段 -1）+ 头尾 ≤3 槽/端标量吸附。
        //   判据与阈值见 `enum { P6_GAP = 11 }` 上面那段推导。
        //   与旧路互斥：kk<64（或 kk 非 4 的倍数）时 p6Dma 恒 false ⇒ 逐字节仍是 v378 的兜底循环。
        if (p6Tail) {
            // [v379 · 真机硬条件] 行跨步必须是 64 B 整数倍（kk%8==0）才允许走后缀 DMA。
                //   实测（(256,75) x hits~3，64 B 吸附那一版）：
                //     k=64 / 96 / 128 (kk%8==0) => mis=0；k=68 / 100 (kk%8!=0) => mis=372 / 360。
                //   病象固定：每条查询的 DMA 窗口两端各丢一个 64 B 网格单元（4 槽），
                //   空洞恒为 [hd, hd+4) 与 [tl-4, tl)。=> 硬件把落盘网格锚在**每行行首**
                //   （a.o0 + i*kk*8）；行跨步非 64 B 整数倍时行相位逐行漂移，
                //   绝对地址吸附公式与硬件锚点不再一致；行跨步对齐时两者恒等 => mis=0。
                const bool p6Dma = (kk >= 64) && (kk <= (int64_t)P6_TCH) && ((kk & 7) == 0);
            LocalTensor<int64_t> tb2(TPosition::VECCALC, oTAIL, (uint32_t)P6_TCH);
            GlobalTensor<int64_t> gb0;
            GlobalTensor<int64_t> gb1;
            const uint64_t pb0 = reinterpret_cast<uint64_t>(a.o0);
            if (p6Dma) {
                for (int64_t t = 0; t < kk; ++t) { tb2.SetValue((uint32_t)t, (int64_t)-1); }
                gb0.SetGlobalBuffer(a.o0);
                gb1.SetGlobalBuffer(a.o1);
                SetFlag<HardEvent::S_MTE3>(0);
                WaitFlag<HardEvent::S_MTE3>(0);
            }
            for (int64_t q = 0; q < nq; ++q) {
                const int64_t i = qbase + q;
                const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
                const int64_t gap = kk - cs;
                if (gap <= 0) { continue; }                  // 填充率 100 %：一个空槽都没有 ⇒ 零成本
                if (p6Dma && gap >= (int64_t)P6_GAP) {
                    const int64_t sbeg = i * kk + cs;
                    const int64_t send = i * kk + kk;
                    // 32 B 网格吸附：起点/终点各自下取整到绝对字节 32 B 边界（行跨步 8 B，槽 = 8 B）
                    // [v379 · 实测] DataCopyPad 的落盘网格是 **64 B**（32 B 吸附实测两端各丢 32 B：真机
                    //   (256,75,K=100,h3) 的 i2 出现空洞 [cs+3, cs+7) 与 [kk-4, kk)，即两端各被裁掉一个 32 B 块
                    //   ⇒ 硬件把 dst 上取整到 64 B、尾部下取整到 64 B。故吸附用 63/8/7。
                    const uint32_t php = (uint32_t)((pb0 + (uint64_t)(sbeg * 8)) & 63u) >> 3;
                    const int64_t hd = sbeg + (int64_t)((8u - php) & 7u);
                    const int64_t tl = send - (int64_t)(((uint32_t)((pb0 + (uint64_t)(send * 8)) & 63u)) >> 3);
                    const int64_t len = tl - hd;
                    if (len >= 8) {                          // 网格内 ≥1 个 64 B 块才值得发
                        for (int64_t c = sbeg; c < hd; ++c) { RadiusPut(a.o0, a.o1, c, -1, -1, a0, b0, a1, b1); }
                        for (int64_t c = tl; c < send; ++c) { RadiusPut(a.o0, a.o1, c, -1, -1, a0, b0, a1, b1); }
                        DataCopyExtParams cp;
                        cp.blockCount = (uint16_t)1u;
                        cp.blockLen = (uint32_t)(len * 8);
                        cp.srcStride = 0u;
                        cp.dstStride = 0u;
                        cp.rsv = 0u;
                        DataCopyPad(gb0[hd], tb2, cp);
                        DataCopyPad(gb1[hd], tb2, cp);
                        continue;
                    }
                }
                for (int64_t c = cs; c < kk; ++c) {
                    RadiusPut(a.o0, a.o1, i * kk + c, -1, -1, a0, b0, a1, b1);
                }
            }
            if (p6Dma) {
                SetFlag<HardEvent::MTE3_S>(0);
                WaitFlag<HardEvent::MTE3_S>(0);
            }
        }"""
s = s.replace(old2, NEW)

assert "\r\n" not in s
p.write_bytes(s.encode("utf-8"))
n1 = len(s.encode("utf-8"))
print("ok %d -> %d B (delta %+.2f KB)" % (n0, n1, (n1 - n0) / 1024.0))
print("v378 radius.cpp =", (ROOT / "ops" / "radius" / "v378-p6tail" / "op_kernel" / "radius.cpp").stat().st_size)
