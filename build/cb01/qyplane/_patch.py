# -*- coding: utf-8 -*-
"""v1400-qyplane 的唯一变量补丁：把「逐查询 DD 次 GM 标量读 + DD+2 次 UB 标量写」
换成「每 chunk DD 次 DataCopyPad 一次搬完」（fp16 再加 DD 次 Cast）。

只改 ops/radius/v1400-qyplane/op_kernel/radius.cpp。
每个替换都带断言（出现次数必须是 1），失败即停，不写文件。
写盘一律 LF。
"""
import io
import hashlib
import sys

P = r"D:\cann_gcc_2026_mfg\ops\radius\v1400-qyplane\op_kernel\radius.cpp"
src = io.open(P, encoding="utf-8", newline="").read()
assert "\r\n" not in src, "源文件已经是 CRLF"
orig_md5 = hashlib.md5(src.encode("utf-8")).hexdigest().upper()
print("before md5", orig_md5, "bytes", len(src.encode("utf-8")))

REPL = []

# ---------------------------------------------------------------- 1. UB 布局
REPL.append((
"""    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    const uint32_t ubEnd = cur;
""",
"""    const uint32_t oQFL = cur; cur = ((cur + (uint32_t)(QM * 4) + 63u) & ~63u);
    // ===== [v1400-qyplane] fp16 查询点 y 的半精度落点（每平面 QM 个 half = 1024 B）=====
    //   *放在 oQFL 之后*：oQY0/oQY1/oQY2/oQCT/oQFL 的地址一律不动 ⇒ UB 布局只在 **fp16** 实体化里
    //   多出这 3 个槽（DD=3 +3 072 B / DD=2 +2 112 B），fp32 实体化逐字节不变。
    //   32 B 落盘安全：三个槽各自 64 B 对齐、间距 1024 B ≫ 32 B（详见 NOTES §9 的实数）。
    const uint32_t oQYH0 = cur; cur = ((cur + (uint32_t)(FP16 ? (QM * 2) : 0) + 63u) & ~63u);
    const uint32_t oQYH1 = cur; cur = ((cur + (uint32_t)(FP16 ? (QM * 2) : 0) + 63u) & ~63u);
    const uint32_t oQYH2 = cur; cur = ((cur + (uint32_t)((FP16 && DD == 3) ? (QM * 2) : 0) + 63u) & ~63u);
    const uint32_t ubEnd = cur;
"""))

# ---------------------------------------------------------------- 2. fp16 落点/视图声明
REPL.append((
"""    LocalTensor<float>    qy2 (TPosition::VECCALC, oQY2, (uint32_t)(DD == 3 ? QM : 1));
""",
"""    LocalTensor<float>    qy2 (TPosition::VECCALC, oQY2, (uint32_t)(DD == 3 ? QM : 1));
    // [v1400-qyplane] fp16 侧：DMA 落点用 `uint16_t` 视图（本地桩里 `half` 是无构造函数的 POD 结构体，
    //   `DataCopyPadExtParams<half>` 的 `T paddingValue = (T)0` 编不过；`uint16_t` 与 `half` 同为 b16、
    //   同 2 字节，真机 `DataCopyPad` 的 b16 类型表同时收这两种），Cast 的源用**同址同长**的 half 视图。
    //   同址双视图在本包已有两处先例（L1000 `tt`/`sel`、L1004/1005 `ix`/`ix64`）。
    LocalTensor<uint16_t> qyh0u(TPosition::VECCALC, oQYH0, (uint32_t)(FP16 ? QM : 1));
    LocalTensor<uint16_t> qyh1u(TPosition::VECCALC, oQYH1, (uint32_t)(FP16 ? QM : 1));
    LocalTensor<uint16_t> qyh2u(TPosition::VECCALC, oQYH2, (uint32_t)((FP16 && DD == 3) ? QM : 1));
    LocalTensor<half>     qyh0 (TPosition::VECCALC, oQYH0, (uint32_t)(FP16 ? QM : 1));
    LocalTensor<half>     qyh1 (TPosition::VECCALC, oQYH1, (uint32_t)(FP16 ? QM : 1));
    LocalTensor<half>     qyh2 (TPosition::VECCALC, oQYH2, (uint32_t)((FP16 && DD == 3) ? QM : 1));
"""))

# ---------------------------------------------------------------- 3. y 的 GM 视图
REPL.append((
"""    gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));
""",
"""    gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));
    // [v1400-qyplane] 查询点 y 的 GM 视图（每次调用只有一次指针赋值，无搬运）
    GlobalTensor<float>    gqy;
    gqy.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
    GlobalTensor<uint16_t> gqyh;
    gqyh.SetGlobalBuffer(reinterpret_cast<__gm__ uint16_t *>(a.y));
"""))

# ---------------------------------------------------------------- 4. 唯一变量本体
OLD_LOAD = """        int64_t remain = 0;
        for (int64_t q = 0; q < nq; ++q) {
            if (FP16) {
                // [v361] 走**原标量函数** RadiusHalf2Float（全 65536 输入与 numpy 逐位对拍过）
                //   ⇒ y0/y1/y2 与标量基线逐位相同，也与 Cast(CAST_NONE) 逐位相同（fp16→fp32 无损）。
                __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (qbase + q) * DD;
                qy0.SetValue((uint32_t)q, RadiusHalf2Float(yh[0]));
                qy1.SetValue((uint32_t)q, RadiusHalf2Float(yh[1]));
                if (DD == 3) { qy2.SetValue((uint32_t)q, RadiusHalf2Float(yh[2])); }
            } else {
                __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qbase + q) * DD;
                qy0.SetValue((uint32_t)q, yf[0]);
                qy1.SetValue((uint32_t)q, yf[1]);
                if (DD == 3) { qy2.SetValue((uint32_t)q, yf[2]); }
            }
            qct.SetValue((uint32_t)q, 0u);
            const bool fl = !canScan;
            qfl.SetValue((uint32_t)q, fl ? 1u : 0u);
            if (!fl) { ++remain; }
        }
"""

NEW_LOAD = """        int64_t remain = 0;
        // ===== [v1400-qyplane · 本包唯一变量] 查询点 y：逐查询标量读 → 每 chunk 一次向量搬运 =====
        //   原路（本 chunk 的 nq 条查询 × 每条 DD 次 GM 标量读 + DD+2 次 UB 标量写，全部串行）：
        //       for q: yh = a.y + (qbase+q)*DD; qy0.SetValue(q, ..); qy1.SetValue(q, ..); [qy2..]
        //   新路（DD 次 DMA 把「nq × DD 行主序矩阵的第 d 列」一次抽成连续 nq 个 float）：
        //       blockCount = nq、blockLen = sizeof(T)、srcStride = (DD-1)*sizeof(T)、dstStride = 0
        //   形状与函数里那条 **默认关、从未真机验证**（L882 自述）的 `#if NRC_GM_PLANE` 支路
        //   （blockCount = nvu、blockLen = 4、srcStride = (DD-1)*4）逐字同形 —— 本包把它用在**查询点**上。
        //   fp16：blockLen = 2 ⇒ 先落 half 平面，再 Cast(half→float, CAST_NONE) 到 qy_d。
        //        `Cast(CAST_NONE)` 与 L1138 那条「原标量函数 RadiusHalf2Float」**逐位相同**
        //        （父包 L1138-1139 注释已写明，两者都是 fp16→fp32 无损扩张）。
        //   32 B 落盘（AGENTS §4 第 1 条）：qy0/qy1/qy2 三槽各自 64 B 对齐、间距 2048 B，
        //        ceil8(nq)*4 <= 2048 B 对一切 nq <= QM=512 成立 ⇒ 任何一次 32 B 落盘都不越本槽（NOTES §9）。
        //   **qct / qfl 一个字都不动**（下面那个循环只剩它们），留作下一炮。
        {
            const uint16_t qbc = (uint16_t)nq;
            // [v1400] QYPLANE_PROBE_ANCHOR
            if (FP16) {
                DataCopyExtParams ycp;
                ycp.blockCount = qbc; ycp.blockLen = 2u;
                ycp.srcStride = (uint32_t)((DD - 1) * 2); ycp.dstStride = 0u; ycp.rsv = 0u;
                DataCopyPadExtParams<uint16_t> ypp;
                ypp.isPad = false;
                DataCopyPad(qyh0u, gqyh[(uint32_t)(qbase * DD) + 0u], ycp, ypp);
                DataCopyPad(qyh1u, gqyh[(uint32_t)(qbase * DD) + 1u], ycp, ypp);
                if (DD == 3) { DataCopyPad(qyh2u, gqyh[(uint32_t)(qbase * DD) + 2u], ycp, ypp); }
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
                Cast(qy0, qyh0, RoundMode::CAST_NONE, (int)nq);
                Cast(qy1, qyh1, RoundMode::CAST_NONE, (int)nq);
                if (DD == 3) { Cast(qy2, qyh2, RoundMode::CAST_NONE, (int)nq); }
                SetFlag<HardEvent::V_S>(0);      // 向量写 qy_d → 下面逐查询标量写 qct/qfl
                WaitFlag<HardEvent::V_S>(0);
            } else {
                DataCopyExtParams ycp;
                ycp.blockCount = qbc; ycp.blockLen = 4u;
                ycp.srcStride = (uint32_t)((DD - 1) * 4); ycp.dstStride = 0u; ycp.rsv = 0u;
                DataCopyPadExtParams<float> ypp;
                ypp.isPad = false;
                DataCopyPad(qy0, gqy[(uint32_t)(qbase * DD) + 0u], ycp, ypp);
                DataCopyPad(qy1, gqy[(uint32_t)(qbase * DD) + 1u], ycp, ypp);
                if (DD == 3) { DataCopyPad(qy2, gqy[(uint32_t)(qbase * DD) + 2u], ycp, ypp); }
                SetFlag<HardEvent::MTE2_V>(0);
                WaitFlag<HardEvent::MTE2_V>(0);
            }
        }
        for (int64_t q = 0; q < nq; ++q) {
            qct.SetValue((uint32_t)q, 0u);
            const bool fl = !canScan;
            qfl.SetValue((uint32_t)q, fl ? 1u : 0u);
            if (!fl) { ++remain; }
        }
"""
REPL.append((OLD_LOAD, NEW_LOAD))

out = src
for old, new in REPL:
    n = out.count(old)
    assert n == 1, "锚点出现 %d 次（必须 1）：%r" % (n, old[:70])
    out = out.replace(old, new)

assert "\r\n" not in out
data = out.encode("utf-8")
io.open(P, "wb").write(data)
print("after  md5", hashlib.md5(data).hexdigest().upper(), "bytes", len(data))
print("crlf", data.count(b"\r\n"), "lines", data.count(b"\n"))
