# -*- coding: utf-8 -*-
"""[v783-utable] `RadiusVecGateScan{,_Half}` 的块内字节偏移表：1024 次标量 SetValue -> int32 向量倍增。

血统 `v780-cellsfill`。唯一变量 = 两处（fp32 / fp16 各一处）**同一张表**的造法：
  `for (e < VEC_CH) idx.SetValue(e, e*(DD*4));`  （VEC_CH=1024 ⇒ 每核 1024 次标量 UB 写）
改为：
  8 次标量写种子 `[0..7]` + `log2(1024/8)=7` 次 `Adds(ix[span], ix, span, span)` 倍增 + 1 次 `Muls(·, DD*4)`。

依据（今日真机，千域云 `driver2`）：
  · `v781-probe-muls32` / `adds32` / `cast32` 三发全 `verify=PASS mismatches=0/768000`
    ⇒ int32 `Muls`/`Adds`（运行时标量）可用；AGENTS §0.5 那条「造表向量化 4/4 RE」是坏仪器 `driver27` 的假读数。
  · 倍增形态逐字抄本仓已在跑的那一处：`RadiusQueryCells` 里
    `for (span=8; span<u.slab; span*=2) Adds(u.serial[span],u.serial,(float)span,span);`（float 版），
    这里只换类型 int32；`ix[span]` 的起始偏移 = span 个 int32 = 4·span B，span>=8 ⇒ 至少 32 B 对齐。
  · 表内容不变：`idx[e] = e*(DD*4)`，DD*4 <= 12，e < 1024 ⇒ 最大 12288，int32/uint32 同位模式一致。

账：每核 1024 次标量 UB 写（≈0.6~1.1 µs，AGENTS §0.1 记的「每核造表 1.1 µs 硬地板」就是它）
    -> 16 条向量指令。µs 四格（c1/c2/c7/c8）走的就是这条 fp32/fp16 grid 臂 ⇒ 直接受益。

用法: python -X utf8 -B build/cloud24_mk783.py
"""
import hashlib
import pathlib
import shutil

BASE = "v780-cellsfill"
NEW = "v783-utable"

A_TAB = """    for (uint32_t e = 0; e < (uint32_t)VEC_CH; ++e) {
        idx.SetValue(e, e * (uint32_t)(DD * 4));
    }
    PipeBarrier<PIPE_ALL>();
"""
S_TAB = """    // ===== [v783 · 本包唯一变量] 偏移表向量化 =====
    //   原来 VEC_CH(=1024) 次标量 `SetValue`（每核固定成本，µs 四格的结构地板之一）；
    //   改成 8 次种子写 + 7 次 int32 `Adds` 倍增 + 1 次 `Muls`，内容逐项相同。
    {
        LocalTensor<int32_t> ixI = idx.ReinterpretCast<int32_t>();
        for (uint32_t j = 0u; j < 8u; ++j) { ixI.SetValue(j, (int32_t)j); }
        PipeBarrier<PIPE_V>();
        for (uint32_t span = 8u; span < (uint32_t)VEC_CH; span *= 2u) {
            Adds(ixI[span], ixI, (int32_t)span, (int32_t)span);
            PipeBarrier<PIPE_V>();
        }
        Muls(ixI, ixI, (int32_t)(DD * 4), (int32_t)VEC_CH);
        PipeBarrier<PIPE_ALL>();
    }
"""


def main():
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NEW}")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    assert b"\r\n" not in raw
    text = raw.decode("utf-8")
    got = text.count(A_TAB)
    assert got == 2, f"锚点命中 {got} 次（应为 fp32/fp16 各一）"
    text = text.replace(A_TAB, S_TAB)
    out = text.encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    (dst / "NOTES.md").write_text(
        f"# {NEW}\n\n"
        f"- 血统：`{BASE}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`）⇒ 本包 md5 `{hashlib.md5(out).hexdigest().upper()}`，"
        f"{len(out)} B（{len(out)-len(raw):+d}）。\n"
        f"- 唯一变量：`RadiusVecGateScan`（L565-568）与 `RadiusVecGateScanHalf`（L751-754）里同一张块内字节偏移表，"
        f"`VEC_CH(=1024)` 次标量 `SetValue` 换成 8 次种子写 + 7 次 int32 `Adds` 倍增 + 1 次 `Muls`。表内容逐项相同。\n"
        f"- 为什么不是已闭方向：AGENTS §0.5 第 1 条「造表向量化 4/4 RE」的全部 4 条读数产自坏仪器 `driver27`；"
        f"今日 `v781-probe-{{muls32,adds32,cast32}}` 在同一台 910B2 上用 `driver2` 各跑 40 reps、`mismatches=0/768000` ⇒ 假读数作废。\n"
        f"- 预期：每核 −0.6~1.1 µs（c1 8.86 / c2 7.42 / c7 9.05 / c8 7.57 的 7~13%）；ms 三格为零（同一固定成本摊薄）。\n"
        f"- 预登记判据：判题机 c1 **< 8.3 µs** 或 c7 **< 8.5 µs** 才算赢；任一格劣化 > 3% 视为税。\n"
        f"- 未发（等真机 A/B）。\n",
        encoding="utf-8", newline="\n")
    print(f"{NEW}: md5 {hashlib.md5(out).hexdigest().upper()} {len(out)} B ({len(out)-len(raw):+d})")


if __name__ == "__main__":
    main()
