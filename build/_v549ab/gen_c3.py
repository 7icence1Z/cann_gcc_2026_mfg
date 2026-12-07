# -*- coding: utf-8 -*-
"""c3 形夹具生成器 —— **带真 oracle**（`tools/radius_ref.py`），用于"台上 c3 间歇 WA"的定性。

    python -X utf8 -B build/_v549ab/gen_c3.py <outdir> m K n D bx by fp32|fp16 [r] [cell] [seed] [--noref]

为什么不用 `gen_long.py`：那个只测时间（`ref` 全填 -1，`verify` 必然 FAIL），
而这一轮要回答的是"**同一个二进制会不会有时对有时错**"，必须有真 golden 才能数 mismatch。

## 语义格的选择（重要）

`CELL` 默认 `wrap-attrlocal-global-scan` —— 本项目自 v218 起认定的"我们的语义"格
（`build/cellgap219.py` 用它当 v218 的另一侧）。若某形状上 mismatch 不为 0，
**先换格再怀疑内核**（用 `--cell <name>` 重生成，或 `python tools/radius_ref.py matrix` 看全表）：
一个"格选错了"的假 WA 会把整条定性带偏，这正是本项目已经踩过的坑（S6 拿 attr 比 attrlocal）。

## 输出

`<outdir>/` 里：`x.bin y.bin ptrx.bin ptry.bin ref.bin meta.txt`（格式与 `driver3.cpp` 一致：
`meta.txt` 一行 `m K n D bx by r dtype`；`ref.bin` = 2·m·K 个 `int64`，行主序，每查询 K 个槽、
每槽两个数 `(row0, row1)`）。另写 `golden_info.txt` 记 cell / seed / mismatch 预检。
"""
import importlib.util
import os
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]


def load_ref():
    # [远端生成] 真机也有 python3.12 + numpy ⇒ **夹具可以在机器上直接造**，一个二进制都不用上传
    # （上传路径会把 0D 0A 规整掉，见 `_putraw.py` 顶部）。用 RADIUS_REF 指到远端那份 radius_ref.py。
    p = pathlib.Path(os.environ.get("RADIUS_REF") or (ROOT / "tools" / "radius_ref.py"))
    spec = importlib.util.spec_from_file_location("radius_ref", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main(argv):
    noref = "--noref" in argv
    ign = "--ign" in argv
    # [输入多样性] --dup F : 把 F 比例的 x 行**逐字节抄成 y 的某一行** ⇒ d2 恰为 0 的点重合（含 ign 时 j==i 的剔除判据）
    #              --far F : 把 F 比例的 y 行搬到 [9,10) 远处 ⇒ r 小的时候这批查询**全空**（全 (-1,-1) 槽）
    dup = 0.0
    far = 0.0
    # [坐标量级] --scale S : 把 x/y 整体乘 S（r 由命令行给，也要相应放大）⇒ 测的是**半精度溢出**：
    #   若某条臂把 `d2` 算在 fp16 里，`(1000·Δ)² ≈ 1e6 ≫ 65504` 就变 inf ⇒ 判「不命中」⇒ 整批成片 WA。
    #   本地所有夹具的坐标都在 [0,1)，这一维**从来没测过**。
    scale = 1.0
    # [精确平局] --intcoord=R : 坐标取 [0,R) 的**整数**（fp16 里精确），配 r 使 r² 恰为整数
    #   ⇒ `d2 == r²` 的平局对**成批存在**（R=64、r=5 时每查询约 24 对），
    #   于是这条夹具直接拷问**`<=` 还是 `<`**（本地 519 条 + 我全部夹具都是连续随机数，平局概率为零 ⇒ 这一维从没测过）。
    # --band=lt|le : 用哪一侧的 golden（`radius_ref` 的 cell 里 `band` 键）。
    intcoord = 0
    band = ""
    # [负坐标/大偏移/退化] --shift S：整体平移 S（可负）⇒ 测「坐标含负 / 远离 0」这类输入；
    #   --same：x 的 n 行全取同一点（退化到「所有点重合」）。
    shift = 0.0
    same = False
    for a in argv:
        if a.startswith("--dup="):
            dup = float(a.split("=", 1)[1])
        if a.startswith("--far="):
            far = float(a.split("=", 1)[1])
        if a.startswith("--scale="):
            scale = float(a.split("=", 1)[1])
        if a.startswith("--intcoord="):
            intcoord = int(a.split("=", 1)[1])
        if a.startswith("--band="):
            band = a.split("=", 1)[1]
        if a.startswith("--shift="):
            shift = float(a.split("=", 1)[1])
        if a == "--same":
            same = True
    argv = [a for a in argv if not a.startswith("--")]
    out = pathlib.Path(argv[0])
    m, K, n, D = int(argv[1]), int(argv[2]), int(argv[3]), int(argv[4])
    bx, by = int(argv[5]), int(argv[6])
    dtype = argv[7]
    r = float(argv[8]) if len(argv) > 8 else 0.0977
    cell = argv[9] if len(argv) > 9 else "wrap-attrlocal-global-scan"
    seed = int(argv[10]) if len(argv) > 10 else 20261122
    out.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(seed)
    dt = np.float16 if dtype == "fp16" else np.float32
    if intcoord:
        x = rng.integers(0, intcoord, size=(n, D)).astype(dt)
        y = rng.integers(0, intcoord, size=(m, D)).astype(dt)
    else:
        x = rng.random((n, D)).astype(dt)
        y = rng.random((m, D)).astype(dt)
    if scale != 1.0:
        x = (x.astype(np.float32) * scale).astype(dt)
        y = (y.astype(np.float32) * scale).astype(dt)
    # [负坐标/大偏移] --shift S：整体平移 S（可负）⇒ 测「坐标含负 / 远离 0」这一类，
    #   以及 all-same（--same=1 时 x 全部取同一点）。
    if shift != 0.0:
        x = (x.astype(np.float32) + shift).astype(dt)
        y = (y.astype(np.float32) + shift).astype(dt)
    if same:
        x = np.repeat(x[:1], n, axis=0).astype(dt)
    if dup > 0.0:
        nd = int(round(dup * n))
        idx = rng.choice(n, size=nd, replace=False)
        src = rng.integers(0, m, size=nd)
        x[idx] = y[src]
    if far > 0.0:
        nf = int(round(far * m))
        idx = rng.choice(m, size=nf, replace=False)
        y[idx] = (9.0 + 0.5 * rng.random((nf, D))).astype(dt)
    x.tofile(out / "x.bin")
    y.tofile(out / "y.bin")
    px = np.linspace(0, n, bx + 1).round().astype(np.int64)
    py = np.linspace(0, m, by + 1).round().astype(np.int64)
    px.tofile(out / "ptrx.bin")
    py.tofile(out / "ptry.bin")

    if noref:
        ref = np.full(2 * m * K, -1, dtype=np.int64)
        verdict = "NOREF（只测时间/可重复性）"
    else:
        ref_mod = load_ref()
        case = ref_mod._mk_case(x, y, r, K, px, py, ignore_same=ign,
                               dtype="f16" if dtype == "fp16" else "f32")
        celld = cell
        if band:
            base = [q for q in ref_mod.MATRIX if q["name"] == cell][0]
            celld = dict(base)
            celld["band"] = band
        g = np.asarray(ref_mod.golden(case, celld), dtype=np.int64).reshape(-1)
        assert g.size == 2 * m * K, "golden 尺寸 %d != %d" % (g.size, 2 * m * K)
        ref = g
        live = int(np.sum(ref.reshape(-1, 2)[:, 0] >= 0))
        verdict = "cell=%s band=%s int=%d ign=%d 活槽=%d/%d(%.1f%%)" % (
            cell, band or "le", intcoord, int(ign), live, m * K, 100.0 * live / (m * K))
    ref.tofile(out / "ref.bin")
    (out / "meta.txt").write_text("%d %d %d %d %d %d %s %s"
                                  % (m, K, n, D, bx, by, r, dtype), encoding="utf-8")
    (out / "golden_info.txt").write_text("cell=%s seed=%d ign=%d %s\n"
                                         % (cell, seed, int(ign), verdict),
                                         encoding="utf-8")
    print("C3FX %s m=%d K=%d n=%d D=%d bx=%d by=%d r=%g dtype=%s | %s | x=%.1f KB ref=%.1f KB"
          % (out.name, m, K, n, D, bx, by, r, dtype, verdict,
             (out / "x.bin").stat().st_size / 1024.0, (out / "ref.bin").stat().st_size / 1024.0))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
