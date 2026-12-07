# -*- coding: utf-8 -*-
"""生成 v572 对拍夹具（F1–F10），oracle = 冻结格 `wrap-attr-global-scan-beyondclamp`。

    python -X utf8 -B build/v572_verify/mkfx.py [fx ...]

为什么要自己造：
  * `build/_v549ab/gen_fx.py` 只造单批（`px=[0,n]`），而 F2/F3/F9/F10 要 `bx=2` / `by=2`；
  * 它的 oracle 用 float64 `sum(axis=1)` 累加，内核是 **float32 逐维顺序累加**
    ⇒ 阈值附近可能翻结论。这里直接调 `tools/radius_ref.py` 的 `golden()`
    （float32 顺序累加，与内核算术域一致），并强制阈值裕度 > 3e-5。

钉死的三条：
  1. 坐标 `[0,1)`（与真机 wr driver 同域），`r` 按密度公式反推（D=2 用 πr²，D=3 用 4/3πr³）；
  2. `ref.bin` 是 `radius_ref.golden(case, 'wrap-attr-global-scan-beyondclamp')` 的原样输出
     —— 与 `tools/radius_ref.py` 逐字节同源，不是我另写的一套语义；
  3. `meta.txt` = `m K n D bx by r dtype [ign]`，`ign` 只在需要时给（driver3 兼容 8/9 字段）。
"""
import pathlib
import sys

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import radius_ref  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "fx"
CELL = "wrap-attr-global-scan-beyondclamp"
MARGIN = 3e-5
SEED0 = 20261122

# name: (m, K, n, D, bx, by, dtype, fill, ign)
#   fill = 期望命中数 / K（0.12125 = c1 的实测填充率；2.5 = 稠密，专打「命中满 K 早退 + 前缀截断」）
FIXTURES = {
    "F1": dict(m=75,  K=8,  n=1024, D=3, bx=1, by=1, dt="fp32", fill=0.12125, ign=0),
    "F2": dict(m=20,  K=16, n=1024, D=2, bx=2, by=2, dt="fp32", fill=0.12125, ign=0),
    "F3": dict(m=20,  K=16, n=256,  D=2, bx=1, by=2, dt="fp16", fill=0.12125, ign=0),
    "F4": dict(m=75,  K=32, n=1024, D=3, bx=1, by=1, dt="fp16", fill=0.12125, ign=0),
    "F5": dict(m=200, K=64, n=4096, D=2, bx=1, by=1, dt="fp32", fill=0.12125, ign=0),
    "F6": dict(m=200, K=64, n=2048, D=3, bx=1, by=1, dt="fp16", fill=0.12125, ign=0),
    "F7": dict(m=75,  K=8,  n=1025, D=3, bx=1, by=1, dt="fp32", fill=0.12125, ign=0),
    "F8": dict(m=75,  K=8,  n=4097, D=3, bx=1, by=1, dt="fp32", fill=0.12125, ign=0),
    "F9": dict(m=20,  K=16, n=1024, D=2, bx=2, by=2, dt="fp32", fill=2.5,     ign=0),
    "F10": dict(m=20, K=16, n=1024, D=2, bx=2, by=2, dt="fp32", fill=0.12125, ign=1),
    # ---- [v593] 判题 8 格的同形夹具（m/K/n/D/bx/by 按 AGENTS/specialize 反解；
    #      fill = c1 的实测填充率 0.12125，与 F1-F10 同源口径）----
    "J1": dict(m=75,  K=32, n=1025, D=3, bx=1, by=1, dt="fp32", fill=0.12125, ign=0),
    "J7": dict(m=75,  K=32, n=1025, D=3, bx=1, by=1, dt="fp16", fill=0.12125, ign=0),
    "J8": dict(m=20,  K=8,  n=1025, D=2, bx=1, by=2, dt="fp16", fill=0.12125, ign=0),
    "J3": dict(m=400, K=64, n=2049, D=3, bx=1, by=1, dt="fp16", fill=0.12125, ign=0),
}


def density_r(hits, n, D):
    if D == 2:
        return float(np.sqrt(hits / (np.pi * n)))
    return float(np.cbrt(3.0 * hits / (4.0 * np.pi * n)))


def d2_all(x, y, D):
    """float32 逐维顺序累加（= 内核 `Adds/Mul/Add` 的次序），返 (m, n) float32。"""
    out = None
    for dd in range(D):
        t = (x[None, :, dd] - y[:, None, dd]).astype(np.float32)
        q = (t * t).astype(np.float32)
        out = q if out is None else (out + q).astype(np.float32)
    return out


def build(name, spec):
    m, K, n, D = spec["m"], spec["K"], spec["n"], spec["D"]
    hits = spec["fill"] * K
    r0 = density_r(hits, n, D)
    # ⚠ r 先定成**字符串**再用：host 收到的是 meta 里那 8 位小数 ⇒ oracle 必须用同一个值，
    #   否则 float32(r) 可能在最后一位不同，r2 差 1 ulp 就会在阈值附近翻结论。
    r_str = "%.8f" % r0
    r = float(r_str)
    r2 = np.float32(np.float32(r) * np.float32(r))
    best = None
    for bump in range(500):
        seed = SEED0 + bump
        case = radius_ref.gen_case(seed, n, m, D, bx=spec["bx"], by=spec["by"], k=K,
                                  r=r, ignore_same=bool(spec["ign"]),
                                  dtype=("f16" if spec["dt"] == "fp16" else "f32"))
        d2 = d2_all(np.asarray(case.x, np.float32), np.asarray(case.y, np.float32), D)
        margin = float(np.min(np.abs(d2 - r2)))
        if best is None or margin > best[0]:
            best = (margin, seed, case)
        if margin > MARGIN:
            break
    margin, seed, case = best
    if margin <= 0.0:
        raise SystemExit("%s: 存在 d2 与 r2 完全相等的点（<= vs < 会翻结论），换参数" % name)

    out = radius_ref.golden(case, CELL)
    px = np.ascontiguousarray(case.ptr_x, np.int64)
    py = np.ascontiguousarray(case.ptr_y, np.int64)

    d = OUT / name
    d.mkdir(parents=True, exist_ok=True)
    np.asarray(case.x, "<f4").tofile(str(d / "x.bin"))
    np.asarray(case.y, "<f4").tofile(str(d / "y.bin"))
    if spec["dt"] == "fp16":
        # 写盘时必须是半精度位型（driver3 按 meta 的 dtype 解释）
        xh = np.asarray(case.x, np.float32).astype(np.float16)
        yh = np.asarray(case.y, np.float32).astype(np.float16)
        assert np.array_equal(xh.astype(np.float32), np.asarray(case.x, np.float32))
        assert np.array_equal(yh.astype(np.float32), np.asarray(case.y, np.float32))
        xh.astype("<f2").tofile(str(d / "x.bin"))
        yh.astype("<f2").tofile(str(d / "y.bin"))
    px.astype("<i8").tofile(str(d / "ptrx.bin"))
    py.astype("<i8").tofile(str(d / "ptry.bin"))
    out.astype("<i8").tofile(str(d / "ref.bin"))
    fields = "%d %d %d %d %d %d %s %s" % (m, K, n, D, spec["bx"], spec["by"], r_str, spec["dt"])
    if spec["ign"]:
        fields += " 1"
    (d / "meta.txt").write_text(fields + "\n", encoding="ascii", newline="\n")

    # 诊断：有多少查询命中、多少顶满 K、多少命中跨过 xb（回绕序才分岔）
    filled = int((out[0] != -1).sum())
    per_q = [(out[0, i * K:(i + 1) * K] != -1).sum() for i in range(m)]
    full_q = sum(1 for c in per_q if c >= K)
    straddle = 0
    if spec["bx"] > 1:
        for i in range(m):
            js = out[1, i * K:(i + 1) * K]
            js = js[js >= 0]
            b = int(np.searchsorted(py, i, side="right") - 1)
            b = min(max(b, 0), spec["by"] - 1)
            if b >= spec["bx"]:
                b = spec["bx"] - 1
            xb = int(px[b])
            if (js < xb).any() and (js >= xb).any():
                straddle += 1
    print("%-4s seed=%d n=%d m=%d K=%d D=%d bx=%d by=%d %s r=%.6f margin=%.2e "
          "filled=%d/%d full_q=%d straddle=%d  meta=%r"
          % (name, seed, n, m, K, D, spec["bx"], spec["by"], spec["dt"], r, margin,
             filled, m * K, full_q, straddle, fields))


def main(argv):
    names = argv or list(FIXTURES)
    OUT.mkdir(parents=True, exist_ok=True)
    for nm in names:
        build(nm, FIXTURES[nm])
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
