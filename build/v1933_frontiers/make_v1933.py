# -*- coding: utf-8 -*-
"""v1933-us4-direct-entry 生成器（唯一改动 = 入口解 tiling 的落点 + SMALL_US 快路直通）。

用法：
    $env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'; python -X utf8 -B build\\v1933_frontiers\\make_v1933.py

纪律：
  * 只读父包 `ops/radius/v1923-dma-tiling`，只写 `ops/radius/v1933-us4-direct-entry`；
  * 输出 UTF-8 + LF-only（断言源包无 b'\\r'，写回按 b'\\n' join）；
  * 按**行号**定位替换块，并在替换前断言四个锚点（避免文本匹配脆弱 / 改错位置）；
  * 不碰 `[CORE-BEGIN]..[CORE-END]`：断言文件 L1..L2499 与 L2539.. 尾逐字节相同。
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PARENT = ROOT / "ops" / "radius" / "v1923-dma-tiling" / "op_kernel" / "radius.cpp"
TARGET = ROOT / "ops" / "radius" / "v1933-us4-direct-entry" / "op_kernel" / "radius.cpp"

HEAD_TEXT = """\
    // ================= [v1933 · 唯一变量 = SMALL_US 直通入口] =================
    // 差分口径：本包只改下面这一段（入口解 tiling 的落点 + 快路直通）；
    //   [CORE-BEGIN]..[CORE-END]（算法本体）、op_host、两个头文件**一个字节不动**。
    // 第二刀切什么（v1923 = 1 次 48 B DMA + MTE2_S 之后仍残留的入口成本）：
    //   ① `RadiusTilingData tiling_data` 只当中转站 ⇒ 12 条 UB 读先进局部标量，快路上**不建结构体**；
    //   ② `KernelRadius<...> op; op.Init(...); op.SetTiling(...)`：SetTiling 再拷 48 B 进 td_ 并换算 12 槽 args_；
    //   ③ `Process()` 的 bid/bn 重算 + 64 B 缓存行接缝相位（off/ph0/ph1/lo0..hi1 一整套）；
    //   ④ `RadiusRunSegs` → `RadiusRunRange` → 才轮到 `if constexpr (SMALL_US) RadiusSmallDirect(...)`。
    //   ⇒ 快路：解完 tiling 立刻按 RadiusSmallDirect 自己的 fail-closed 闸判一次，命中就**直调并 return**，
    //     连 x 的点 MTE2 DMA 也紧贴 tilUb 读之后发射（中间那上百条标量全免）。
    //   ⇒ 不命中（c2 的 bx>1、c8 的 by>1、任何边界退化）：**一个字节都不写**地落回原 KernelRadius 路径。
    // ★ 快路判据 = Process() 快路 + RadiusSmallDirect fail-closed 闸的**合取**，逐条对齐，不是新语义：
    //   bx==1 ∧ by==1         ⇒ px=[0,n]（题面 L267/L268 钉死端点）⇒ 每查询扫描窗恒 [0,n) 升序（v368 论证）；
    //   n∈[64,2048]           ⇒ RadiusSmallDirect 的点数闸；
    //   k∈[1,64] ∧ k%8==0     ⇒ 点表步长 / UB 预算 / 每核槽段是 64 B 的整数倍；
    //   d∈{2,3}               ⇒ 模板只有这两份实参；
    //   r>0 ∧ r2 有限          ⇒ r<=0 的"整段 -1"契约留给原路，不在快路里复制第二份实现；
    //   (out&63)==0           ⇒ 就是 Process() 快路的 off==0：row0/row1 分界落在 64 B 行首 ⇒ **不欠接缝段**；
    //     （**不能只判 &31**：基址只有 32 B 对齐时，row0 尾段与 row1 头段会同处一条 64 B 行、被两个核写，
    //       Process() 慢路那整套接缝逻辑就是为这种基址存在的；在这里绕过它等于拆掉那条不变式。）
    //   (x&31)==0             ⇒ 点 DMA 的 GM 源 32 B 对齐；
    //   spin==0               ⇒ 不跳过计时尺（判题 host 不写 tiling->spin ⇒ 恒 0；只有探针才非零）；
    //   nq∈[1,16] ∧ nq·k<=1024 ⇒ tot=nq·k 与 o0i/o1i/o0l/o1l 的容量闸（16×64 = 1024）。
    // ★ q0/q1 与 Process() 快路逐字同式（m*bid/bn）；nq<=0 ⇒ 本核无查询可写，直接 return（同义）。
    uint32_t tvN;
    uint32_t tvM;
    uint32_t tvD;
    uint32_t tvK;
    uint32_t tvBx;
    uint32_t tvBy;
    uint32_t tvFp16;
    uint32_t tvIgn;
    uint32_t tvSpin;
    uint32_t tvQblk;
    float tvR2;
    float tvR;
"""

FIELD_TEXT = """\
        tvN    = tilUb.GetValue(0u);
        tvM    = tilUb.GetValue(1u);
        tvD    = tilUb.GetValue(2u);
        tvK    = tilUb.GetValue(3u);
        tvBx   = tilUb.GetValue(4u);
        tvBy   = tilUb.GetValue(5u);
        tvFp16 = tilUb.GetValue(6u);
        tvIgn  = tilUb.GetValue(7u);
        union { uint32_t u; float f; } cvR2;
        cvR2.u = tilUb.GetValue(8u);
        tvR2   = cvR2.f;
        union { uint32_t u; float f; } cvR;
        cvR.u  = tilUb.GetValue(9u);
        tvR    = cvR.f;
        tvSpin = tilUb.GetValue(10u);
        tvQblk = tilUb.GetValue(11u);
"""

FAST_TEXT = """\
#ifdef RADIUS_HAVE_VEC
    if constexpr (SMALL_US) {
        const int64_t fm = static_cast<int64_t>(tvM);
        const int64_t fk = static_cast<int64_t>(tvK);
        const int64_t fn = static_cast<int64_t>(tvN);
        const bool fastOK =
            (tvBx == 1u) && (tvBy == 1u) && (tvSpin == 0u) &&
            (tvN >= 64u) && (tvN <= 2048u) && (tvK > 0u) && (tvK <= 64u) && ((tvK & 7u) == 0u) &&
            (tvD == 2u || tvD == 3u) && (tvR > 0.0f) && (tvR2 <= 3.402823466e38f) &&
            ((reinterpret_cast<uint64_t>(out) & 63ULL) == 0ULL) &&
            ((reinterpret_cast<uint64_t>(x) & 31ULL) == 0ULL);
        if (fastOK) {
            const int64_t bn = static_cast<int64_t>(GetBlockNum());
            const int64_t bid = static_cast<int64_t>(GetBlockIdx());
            if (bn > 0 && bid >= 0 && bid < bn) {
                const int64_t q0 = fm * bid / bn;
                const int64_t q1 = fm * (bid + 1) / bn;
                const int64_t nq = q1 - q0;
                if (nq <= 0) {
                    return;   // 与 Process() 快路 q0>=q1 的 return 同义：本核零槽可写
                }
                const int64_t ze = fm * fk;
                if (nq <= 16 && nq * fk <= 1024) {
                    RadiusCoreArgs fa;
                    fa.m = fm;
                    fa.k = fk;
                    fa.by = 1;
                    fa.bx = 1;
                    fa.n = fn;
                    fa.q0 = q0;
                    fa.q1 = q1;
                    fa.r2 = tvR2;
                    fa.r = tvR;
                    fa.ignSame = (tvIgn != 0u);
                    fa.x = reinterpret_cast<__gm__ uint8_t *>(x);
                    fa.y = reinterpret_cast<__gm__ uint8_t *>(y);
                    fa.px = reinterpret_cast<__gm__ int64_t *>(ptr_x);
                    fa.py = reinterpret_cast<__gm__ int64_t *>(ptr_y);
                    fa.o0 = reinterpret_cast<__gm__ int64_t *>(out);
                    fa.o1 = fa.o0 + ze;
                    // seg/probe/bhead/qblk/n0/head 走结构体的默认初值（false/false/false/0/0/0）。
                    bool hit = false;
                    if constexpr (sizeof(DT_X) == 2u) {
                        hit = (tvD == 3u) ? RadiusSmallDirect<3, true>(fa, q0, q1, 0, ze, 0, ze)
                                          : RadiusSmallDirect<2, true>(fa, q0, q1, 0, ze, 0, ze);
                    } else {
                        hit = (tvD == 3u) ? RadiusSmallDirect<3, false>(fa, q0, q1, 0, ze, 0, ze)
                                          : RadiusSmallDirect<2, false>(fa, q0, q1, 0, ze, 0, ze);
                    }
                    if (hit) {
                        return;   // 快路兑现：0 次 KernelRadius 构造 / 0 次 SetTiling 48 B 拷贝 / 0 次接缝计算
                    }
                }
            }
        }
    }
#endif
"""

FALLBACK_TEXT = """\
    // ---- 落回原路：只在这里把局部标量装配成结构体（快路不付这笔账） ----
    RadiusTilingData tiling_data;
    tiling_data.n          = tvN;
    tiling_data.m          = tvM;
    tiling_data.d          = tvD;
    tiling_data.k          = tvK;
    tiling_data.bx         = tvBx;
    tiling_data.by         = tvBy;
    tiling_data.isFp16     = tvFp16;
    tiling_data.ignoreSame = tvIgn;
    tiling_data.r2         = tvR2;
    tiling_data.r          = tvR;
    tiling_data.spin       = tvSpin;
    tiling_data.qblk       = tvQblk;
"""


def main():
    raw = PARENT.read_bytes()
    assert b"\r" not in raw, "父包含 CR，拒绝继续"
    lines = raw.split(b"\n")
    if lines and lines[-1] == b"":
        lines = lines[:-1]
    n0 = 2499          # L2500 = RadiusTilingData tiling_data;
    i_field = 2521     # L2522 = 逐字段注释
    i_close = 2538     # L2539 = }
    assert lines[n0].strip() == b"RadiusTilingData tiling_data;", lines[n0]
    assert lines[n0 + 1].strip() == b"{", lines[n0 + 1]
    assert lines[i_field].strip().startswith("// 逐字段按 offsetof 顺序取".encode()), lines[i_field]
    assert lines[i_close].strip() == b"}", lines[i_close]
    assert lines[i_close + 1].startswith(b"    KernelRadius<DT_X, SMALL_US> op;"), lines[i_close + 1]
    body_front = lines[n0 + 2:i_field]          # L2502..L2521：注释 + DMA + MTE2_S（逐字保留，仅下方两条注释随快路改口径）
    assert body_front[0].strip().startswith("// UB 用偏移 0 的 64 B".encode()), body_front[0]
    body_front[0] = ("        // UB 用偏移 0 的 64 B：本段完全发生在 RadiusSmallDirect / op.Process() **之前**"
                     "（UB 全空、无任何在用缓冲），").encode()
    assert body_front[1].strip().startswith("// 读完即离开作用域".encode()), body_front[1]
    body_front[1] = ("        // 读完即离开作用域；快路里紧接 RadiusSmallDirect、落回时由 Process 接手 UB，"
                     "两者首写都不在 0..63").encode()
    body_front.insert(2, ("        // （mk8 在查询循环里才写偏移 0）⇒ 与本段 12 条标量读结构上零冲突。").encode())
    old_fields = b"\n".join(lines[i_field:i_close])
    assert b"tiling_data.n          = tilUb.GetValue(0u);" in old_fields
    assert b"tiling_data.qblk       = tilUb.GetValue(11u);" in old_fields

    new_block = (
        HEAD_TEXT.encode() + b"\n"
        + b"    {\n"
        + b"\n".join(body_front) + b"\n"
        + FIELD_TEXT.encode()
        + b"    }\n"
        + FAST_TEXT.encode()
        + FALLBACK_TEXT.encode()
    )
    out_lines = lines[:n0] + [new_block.rstrip(b"\n")] + lines[i_close + 1:]
    out = b"\n".join(out_lines) + b"\n"

    assert b"\r" not in out
    assert out.startswith(b"\n".join(lines[:n0]) + b"\n"), "头部被意外改动"
    TARGET.write_bytes(out)
    print("WROTE", TARGET)
    print("bytes", len(out), "lines", out.count(b"\n"))

    # 自检：CORE 段逐字节未动（CORE-BEGIN 在 L59，CORE-END 在 L2240）
    old_core = b"\n".join(lines[58:2240])
    new_lines = out.split(b"\n")[:-1]
    # 新文件的 CORE 段行号不变（改动全在 L2500 之后）
    new_core = b"\n".join(new_lines[58:2240])
    assert old_core == new_core, "CORE 段被改了！"
    print("CORE 段逐字节相同：OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
