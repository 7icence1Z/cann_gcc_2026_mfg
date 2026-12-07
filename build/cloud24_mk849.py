# -*- coding: utf-8 -*-
"""v849-probe-deint2：把 `RadiusCellLoad` 的解交错 `Gather` 做**两遍** ⇒
测出「一遍全量解交错」的精确价（c4 与 c5 同一发里都能读）。

为什么这条读数最值钱（本机无 NPU，以下全是 `[UNVERIFIED]` 推理）：
  · cells 臂每格都要把**全部 n 个点**重新 DMA + 解交错一遍（`RadiusCellGroup` 的 slab 循环）。
  · 解交错 = `DD` 次 `Gather(u.plane(d), u.raw, u.stride, 4u*d, bulk)`，按 §0.1 的 gatherb 单价
    （≈1.5 cycle/lane）摊：c4 = 2 格 × 20480 点 × 2 维 ≈ 82k lane，c5 = 1 格 × 61440 点 × 3 维 ≈ 184k lane
    ⇒ 估计 68 µs / 153 µs，分别是 c4 的 10%、c5 的 49%。
  · 但这个 1.5 cycle/lane 从未在「大块连续 lane」上量过（§0.1 那次是 ~447 lane 的小压实）。
    今晚 `v844` 已经证明「650 次标量 GM 读」几乎免费 ⇒ 单价假设不可靠，必须实测。
  · 若实测很贵 ⇒ **可做的替换是「不把点解交错，直接在交错缓冲上算盒距离」**：
    每 lane 一份 `lo/hi` 广播向量（`j%2` 交替），`clamp` 后求平方，再把相邻两 lane 相加
    ⇒ 盒测从「2 维 × 13 条算术 + 2 次解交错 gather」变成「5 条算术 + 1 次成对相加 + 1 次半长 gather」。
  · 若实测便宜 ⇒ 这条线关闭，c4/c5 的成本表里该项改记 ~0，cells 臂真的到底了。

仪器性质：**纯加法且幂等**（同一份 mask/表再 Gather 一次，写回同一个 `u.plane(d)`）⇒
`u.plane` 内容逐位不变 ⇒ 输出逐字节不变 ⇒ 预期 **8/8 Pass、precision 全 1**。
优化器无法消除它（`Gather` 是有副作用的 intrinsic 调用）。
"""
import hashlib
import pathlib
import shutil

NAME = "v849-probe-deint2"
SRC = "v810-rowdma2-nof2"

OLD = """        for (int d=0; d<DD; ++d) { Gather(u.plane(d), u.raw, u.stride, 4u*d, (uint32_t)bulk); }
        PipeBarrier<PIPE_ALL>();"""

NEW = """        for (int d=0; d<DD; ++d) { Gather(u.plane(d), u.raw, u.stride, 4u*d, (uint32_t)bulk); }
        // ===== [v849 probe] 解交错再做一遍（幂等，写回同一 u.plane(d)）=====
        //   Δt 即「一遍全量解交错」的净价（c4 每核 52 次、c5 每核 90 次，各 ~2048 lane）。
        //   输出逐位不变 ⇒ 预期 8/8 Pass、precision 全 1；优化器删不掉（Gather 有副作用）。
        for (int d=0; d<DD; ++d) { Gather(u.plane(d), u.raw, u.stride, 4u*d, (uint32_t)bulk); }
        PipeBarrier<PIPE_ALL>();"""


def main():
    src = pathlib.Path("ops/radius") / SRC
    dst = pathlib.Path("ops/radius") / NAME
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    kp = dst / "op_kernel" / "radius.cpp"
    raw = kp.read_bytes()
    text = raw.decode("utf-8")
    assert text.count(OLD) == 1
    out = text.replace(OLD, NEW, 1).encode("utf-8")
    assert b"\r\n" not in out
    kp.write_bytes(out)
    md5 = hashlib.md5(out).hexdigest().upper()
    (dst / "NOTES.md").write_text(f"""# {NAME}

**纯加法仪器：把解交错 `Gather` 做两遍，测「一遍全量解交错」的精确价。未发炮。**

## 指纹

- 血统 `ops/radius/{SRC}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`，{len(raw)} B）
- 本包 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B）
- 生成 `build/cloud24_mk849.py`

## 唯一变量

`RadiusCellLoad`（L1470）的 `for (int d=0; d<DD; ++d) {{ Gather(...); }}` **原样再来一遍**。

- 同一 `src`/`table`/`offset`/`count`，写回**同一个** `u.plane(d)` ⇒ 幂等 ⇒ `u.plane` 逐位不变
  ⇒ 输出逐字节不变 ⇒ 预期 **8/8 Pass、precision 全 1**。
- 有副作用的 intrinsic 调用，优化器不会消除。

## 这条读数决定的事

cells 臂（c4/c5 专用）每格都把**全部 n 个点**重扫一遍：每 slab 一次 `DataCopy` + `DD` 次
`Gather` 解交错 + 盒距离 + `DD+1` 次 `GatherMask` 压实。按 §0.1 的 1.5 cycle/lane 摊，
解交错值 c4 ≈ 68 µs（10%）、c5 ≈ 153 µs（49%）；但那个单价从未在大块连续 lane 上量过
（`v844` 刚证明 650 次标量 GM 读几乎免费 ⇒ 单价假设不可靠）。

- **贵**（`c4 +40 µs` 以上 ∧ `c5 +100 µs` 以上）⇒ 立项「交错态盒测」：每 lane 一份 `lo/hi` 广播向量，
  `clamp` 后平方，相邻两 lane 相加 ⇒ 盒测不再需要解交错（`Gather` 次数砍掉一半以上）。
  这是 c5 唯一可能的 20%+ 杠杆。
- **便宜**（各 < 15 µs）⇒ 解交错不是成本项，cells 臂的成本表要重画；同时说明 §0.1 的
  gatherb 单价不能外推到长 lane 段。

## 预登记判据

记 `Δ_c = c_本包 − c_v810`（同发窗口用 c1/c2/c3/c6 的中位数归一）：

- `Δ_c4 ≥ 25 µs ∧ Δ_c5 ≥ 60 µs` ⇒ **贵**，立交错态盒测。
- `Δ_c4 ≤ 10 µs ∧ Δ_c5 ≤ 25 µs` ⇒ **便宜**，本线关闭。
- 任何格 WA / precision<1 ⇒ 探针失灵（先查是不是 `PipeBarrier<PIPE_ALL>` 被挪动导致读写别名）。

## 门禁

`_suite_vec` 29/29、`_suite_cells` 8/8 必须全 PASS（纯加法）。
""", encoding="utf-8", newline="\n")
    print(f"{NAME} {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
