# -*- coding: utf-8 -*-
"""v846-probe-exact-n32k：只在 `n > 32768`（= c5 的箱）跳过精确复核 ⇒ 直接量出 c5 的成本二分。

为什么需要它：`v833` 只拆了 c4（c4 一 WA，平台把 c5–c8 全 Skipped）。c5 的 310 µs 至今**没有任何分解**，
而我用「每 lane 1.5 cycle」去摊 c5 的建候选（1 格/核 × 61440 点 × 3 平面解交错 + 3 平面压实）
会算出 >300 µs，与总耗时 310 µs 直接矛盾 ⇒ 说明那个单价在 c5 上不成立，我的模型哪儿错了。
本包把 c5 一刀切成「精确复核」与「其余」两半，读数当场定案：

  · 若 `其余` 很小（c5 读数 ≪ 310）⇒ c5 也是精确复核主导 ⇒ 与 c4 同构，没有新东西。
  · 若 `其余` 很大（c5 读数接近 310）⇒ **c5 是建候选主导**（1 格/核 ⇒ 全量 61440 点只扫一遍，
    但解交错+压实是每点 3 平面），则 c5 的杠杆在构建侧（减平面、ccc 见 NOTES），不在精确复核。

语义影响：仅 `n > 32768` 的用例（c5）输出变错 ⇒ 期望 c5 `Wrong Answer`、c4 及小格照常 Pass。
返回 `nq`（> 0）而不是 0：调用方是 `if (!RadiusCellExact(...)) break;`，返回 0 会**提前跳出 slab 循环**，
那样连建候选都被跳过，读数就废了。返回 `nq` 保证「没填满」⇒ 继续扫完全部点 ⇒ **建候选成本原样保留**。
"""
import hashlib
import pathlib
import shutil

NAME = "v846-probe-exact-n32k"
SRC = "v810-rowdma2-nof2"

OLD = """    const int al = (used+63)&~63;
    int pending = 0;
    for (int q=0; q<nq; ++q) {"""

NEW = """    const int al = (used+63)&~63;
    int pending = 0;
    // ===== [v846 probe] 只对 c5 的 n 箱（n > 32768）跳过整个精确复核 =====
    //   返回 nq（≠0）⇒ 调用方不会 `break`，slab 循环与建候选成本原封不动。
    if (a.n > 32768) { return nq; }
    for (int q=0; q<nq; ++q) {"""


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

**仪器：只在 `n > 32768`（c5 的 n 箱）跳过精确复核，量出 c5 的成本二分。未发炮。**

## 指纹

- 血统 `ops/radius/{SRC}`（md5 `{hashlib.md5(raw).hexdigest().upper()}`，{len(raw)} B）
- 本包 md5 `{md5}`，{len(out)} B（{len(out)-len(raw):+d} B）
- 生成 `build/cloud24_mk846.py`

## 唯一变量

`RadiusCellExact`（L1521）函数体开头插一行：`if (a.n > 32768) {{ return nq; }}`。

- 只有 c5 的 `n ∈ [57344, 65536)` 命中 ⇒ **c4 及其余格子一字未改**（所以 c4 就是同发的窗口计）。
- 返回 `nq` 而非 0：调用方 `if (!RadiusCellExact<DD>(...)) {{ break; }}`，返回 0 会提前跳出 slab 循环
  ⇒ 连**建候选**都跳过，读数就没法拆了。返回 `nq` 表示「一行都没填满」⇒ 继续扫完全部点。

## 为什么这条仪器现在必须有

- `v833`（全格跳过精确复核）只给出 c4 的 `E ≈ 303 µs（46%）`；c4 一 WA，平台就把 c5–c8 全 `Skipped`。
- c5（310 µs）至今**没有分解**。我用「每 lane 1.5 cycle」摊 c5 的建候选会得出 >300 µs，与总耗时矛盾
  ⇒ 说明那个单价在 c5 上不成立，模型哪里错了。二分读数能把口径钉死。

## 预登记判据

记 c5 读数为 `X`，则 `E(c5) ≈ 310 − X + 尾填通胀`（尾填通胀 = 本应落盘的命中槽改走 `-1` 全填，
c5 每行约 128 行/核 ⇒ 量级 5~10 µs，可忽略）。

- `X ≥ 220 µs`（`E(c5) ≤ 90`）⇒ **c5 是建候选主导** ⇒ 杠杆在构建侧（解交错/压实的平面数、每格扫描遍数）。
- `X ≤ 150 µs`（`E(c5) ≥ 160`）⇒ c5 与 c4 同构（精确复核主导）⇒ 构建侧没有 >2% 的空间。
- 任何非 c5 的格子出现 WA ⇒ 探针越界了（`n > 32768` 不该命中它们），读数作废。

## 门禁

`_suite_vec` 29/29 必须 PASS（c5 档 fixture 会因此 FAIL 是**预期**的，本包是仪器不是候选；
`_suite_cells` 里 n>32768 的形状同样会不一致 ⇒ 只核对「除该形状外全 PASS」）。
""", encoding="utf-8", newline="\n")
    print(f"{NAME} {len(out)} B ({len(out)-len(raw):+d}) md5 {md5}")


if __name__ == "__main__":
    main()
