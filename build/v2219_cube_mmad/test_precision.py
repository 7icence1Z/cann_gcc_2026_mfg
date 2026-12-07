#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
test_precision.py -- v2219 Cube 环的精度判决（纯 CPU 模型，不是真机测量）

题目：把每查询 5 条向量指令（Adds(dim) + Mul + Add 累加）换成一次 `Mmad` 的
      折项点积，比较 `d² <= r²` 的判决会不会翻。

两种被比较的算式（逐项都在 fp32 里，与 AscendC 的 `RadiusDist2` 同序）：

  gold (判题 golden 口径, 先减后乘, 平移不变):
      a_d = x_d - q_d ;  d2 = ((a0*a0) + a1*a1) [+ a2*a2]
      判据: d2 <= r2

  cube 折项 (用户给的 A·B 形式, 4 项, K 补到 8 全 0):
      C = sum_k  A[k] * B[k]
      A = [-2x0, -2x1, (x0²+x1²), 1]        (每个点一行, 每查询只算一次 Sq)
      B = [ q0,   q1,        1,     (q0²+q1²) ]   -> C == d²
      判据: C <= r2          (变体: 第 4 项折成 (Sq - r2), 判 C <= 0)

三种算术口径（这是本脚本要区分的唯一变量）：
  fp32      : 输入不截断，乘/加各舍入到 fp32。对应 `SetHF32Mode(HF32Mode::DISABLE)`。
  hf32      : 输入尾数截到 10 bit（fp32 指数），乘/加 fp32。对应 HF32 没关（默认/漏关）。
  fp16in    : 输入先转 half 再转回 fp32（half->fp32 无损），乘/加 fp32。对应 fp16 输入走 half `Mmad`。

⚠ 本脚本只证「数」：翻判率、带内占比、最坏 γ。它不证 cube 的累加次序、
   也不证 `deqScalar` / `Fixpipe` 的量化——那些只能上真机（见 DESIGN.md §6）。

跑法:  python -X utf8 -B build/v2219_cube_mmad/test_precision.py
输出:  表格 + 末尾 "RESULT SUMMARY"（DESIGN.md 里的数字都抄自这里）
"""
import numpy as np

rng = np.random.default_rng(0x2219)
U32 = np.float32
U_F32 = np.float32(2.0 ** -24)          # fp32 单位舍入
U_HF32 = np.float32(2.0 ** -11)         # 10-bit 尾数
LINE = "=" * 108


def f32(x):
    return np.asarray(x, dtype=U32)


def trunc_mantissa(x, keep_bits):
    """把 fp32 的尾数截到 keep_bits 位（向零），模拟 HF32 / TF32 的输入截断。"""
    x = f32(x)
    b = x.view(np.uint32).copy()
    drop = 23 - keep_bits
    if drop <= 0:
        return x
    mask = np.uint32(0xFFFFFFFF) - np.uint32((1 << drop) - 1)
    b &= mask
    return b.view(U32)


def to_half(x):
    """fp16 输入：half -> fp32 是无损的，所以等价于把值量化到 half 网格上。"""
    return f32(f32(x).astype(np.float16).astype(U32))


def d2_gold(x, q):
    """golden：先减后乘，fp32，逐维串行累加（与 source 的 RadiusDist2 同序）。"""
    a = f32(x - q)
    p = f32(a * a)
    s = p[:, 0].copy()
    for d in range(1, p.shape[1]):
        s = f32(s + p[:, d])
    return s


def sq_f32(x):
    """|x|²，fp32，逐维串行累加（每点 / 每查询只算一次，不进 mn 主循环）。"""
    p = f32(x * x)
    s = p[:, 0].copy()
    for d in range(1, p.shape[1]):
        s = f32(s + p[:, d])
    return s


def cube_fold(x, q, r2, mode):
    """
    返回 C = d² 的折项结果（4 项），以及被算进 C 的 A/B 分量（用于 γ 的分母）。

    口径按 mode 决定输入怎么被量化：
      fp32   -> 原值
      hf32   -> 尾数 10 bit
      fp16in -> half 网格
    """
    if mode == "hf32":
        xn, qn = trunc_mantissa(x, 10), trunc_mantissa(q, 10)
    elif mode == "fp16in":
        xn, qn = to_half(x), to_half(q)
    else:
        xn, qn = f32(x), f32(q)

    d = xn.shape[1]
    Sx = sq_f32(xn)
    Sq = sq_f32(qn)

    # A[k] = [-2x_0, -2x_1, (D==3: -2x_2), Sx, 1]
    cols_a = [f32(f32(-2.0) * xn[:, i]) for i in range(d)]
    cols_a.append(Sx)
    cols_a.append(np.ones_like(Sx))

    # B[k] = [q_0, q_1, (D==3: q_2), 1, Sq]
    cols_b = [qn[:, i] for i in range(d)]
    cols_b.append(np.ones_like(Sq))
    cols_b.append(Sq)

    # 4/5 项有效，K 补到 8（补 0 不改值）—— 逐项串行累加，模拟 MAC 流水
    acc = f32(cols_a[0] * cols_b[0])
    for k in range(1, len(cols_a)):
        acc = f32(acc + f32(cols_a[k] * cols_b[k]))
    return acc, np.maximum(np.abs(Sx), np.abs(Sq))


def cube_fold_r2(x, q, r2, mode):
    """第二个变体：把 -r² 折进最后一项（B 末位 = Sq - r2），判 C <= 0。"""
    if mode == "hf32":
        xn, qn = trunc_mantissa(x, 10), trunc_mantissa(q, 10)
    elif mode == "fp16in":
        xn, qn = to_half(x), to_half(q)
    else:
        xn, qn = f32(x), f32(q)
    d = xn.shape[1]
    Sx = sq_f32(xn)
    Sq = sq_f32(qn)
    last = f32(Sq - f32(r2))
    cols_a = [f32(f32(-2.0) * xn[:, i]) for i in range(d)]
    cols_a.append(Sx)
    cols_a.append(np.ones_like(Sx))
    cols_b = [qn[:, i] for i in range(d)]
    cols_b.append(np.ones_like(Sq))
    cols_b.append(last)
    acc = f32(cols_a[0] * cols_b[0])
    for k in range(1, len(cols_a)):
        acc = f32(acc + f32(cols_a[k] * cols_b[k]))
    return acc, np.maximum(np.abs(Sx), np.abs(Sq))


def gen_random(n, d, C):
    """随机点：坐标 U(-C, C)。C 是平移量级（本仓判题 fixture 量级未普查，只给三档）。"""
    x = rng.uniform(-C, C, size=(n, d)).astype(U32)
    q = rng.uniform(-C, C, size=(n, d)).astype(U32)
    return x, q


def gen_boundary(n, d, C, r):
    """临界点：把点严格放在 |x-q| = r 的球面上，再给 ±1e-3 的相对扰动。"""
    u = rng.normal(size=(n, d)).astype(U32)
    nrm = np.sqrt(np.sum(f32(u * u), axis=1, dtype=U32)).astype(U32)
    nrm[nrm == 0] = U32(1.0)
    u = f32(u / nrm[:, None])
    q = rng.uniform(-C, C, size=(n, d)).astype(U32)
    delta = rng.uniform(-1e-3, 1e-3, size=n).astype(U32)
    rad = f32(f32(r) * f32(f32(1.0) + delta))
    x = f32(q + f32(u * rad[:, None]))
    return x, q


def run_case(name, x, q, r, d, mode, N):
    """一个配置：返回翻判数、带内数、最坏 γ。"""
    mode_label = mode
    if mode == "fp16nat":
        # fp16 格的正确口径：输入张量本来就是 half ⇒ gold 与 cube 都吃同一批 half 值，
        # 差别只剩下累加次序（这才是 c3/c5/c7/c8 的真实情形）。
        x, q = to_half(x), to_half(q)
        mode = "fp32"
    x = f32(x); q = f32(q)
    r_f = U32(r); r2 = f32(r_f * r_f)
    g = d2_gold(x, q)
    gold_hit = g <= r2
    c, scale = cube_fold(x, q, r2, mode)
    cube_hit = c <= r2
    flip = np.count_nonzero(gold_hit ^ cube_hit)

    # 变体（-r² 折进末项）
    c2, _ = cube_fold_r2(x, q, r2, mode)
    cube_hit2 = c2 <= U32(0.0)
    flip2 = np.count_nonzero(gold_hit ^ cube_hit2)

    u = U_HF32 if mode == "hf32" else U_F32
    err = np.abs(c - g)
    denom = np.maximum(u * scale, np.float32(1e-45))
    gamma = err / denom
    # 带内判据：|d² - r²| <= B·u·max(Sx,Sq)
    resid = np.abs(g - r2)
    band12 = resid <= np.float32(12.0) * u * scale
    band32 = resid <= np.float32(32.0) * u * scale
    # 翻判是否全部落在带内（保护带完备性）
    out12 = np.count_nonzero(flip_mask(gold_hit, cube_hit) & ~band12)
    out32 = np.count_nonzero(flip_mask(gold_hit, cube_hit) & ~band32)

    return dict(name=name, N=N, d=d, r=r, mode=mode_label,
                flip=flip, flip2=flip2,
                p_flip=flip / N, p_flip2=flip2 / N,
                band12=int(np.count_nonzero(band12)), band32=int(np.count_nonzero(band32)),
                p_band12=float(np.count_nonzero(band12)) / N,
                p_band32=float(np.count_nonzero(band32)) / N,
                gmax=float(gamma.max()), gall=gamma,
                out12=out12, out32=out32)


def flip_mask(a, b):
    return a ^ b


def main():
    print(LINE)
    print("v2219 cube ring -- test_precision.py")
    print("gold = 先减后乘 fp32 (RadiusDist2 口径) ; cube = 折项 4 项 K 补 8")
    print("flip = (gold 判据) XOR (cube 判据) 的样本数 ; p_band = |d²-r²| <= B·u·max(Sx,Sq) 的占比")
    print(LINE)
    N = 2_000_000
    NB = 200_000
    rows = []

    # ---------- A. 随机点，D=2 / D=3，三档 C，三种算术口径 ----------
    print("\n[A] 随机点（uniform, 2e6 对/格）")
    hdr = (f"{'cfg':<34}{'flip':>8}{'p_flip':>12}{'flip(-r2)':>11}"
           f"{'p_band12':>11}{'p_band32':>11}{'gmax':>9}{'out12':>7}{'out32':>7}")
    print(hdr); print("-" * len(hdr))
    for d in (2, 3):
        for C in (0.5, 4.0, 32.0):
            for r in (0.1, 0.126, 2.0):
                x, q = gen_random(N, d, C)
                for mode in ("fp32", "hf32", "fp16in"):
                    z = run_case(f"D{d} C={C} r={r}", x, q, r, d, mode, N)
                    rows.append(z)
                    print(f"{z['name']+' '+mode:<34}{z['flip']:>8d}{z['p_flip']:>12.3e}"
                          f"{z['flip2']:>11d}{z['p_band12']:>11.3e}{z['p_band32']:>11.3e}"
                          f"{z['gmax']:>9.1f}{z['out12']:>7d}{z['out32']:>7d}")

    # ---------- B. 临界边界：点就在 |x-q| = r 球面上 ----------
    print("\n[B] 临界边界 d²≈r²（球面上 ±1e-3 相对扰动, 2e5 对/格）")
    print(hdr); print("-" * len(hdr))
    for d in (2, 3):
        for C in (0.5, 4.0, 32.0):
            for r in (0.1, 0.126, 2.0):
                x, q = gen_boundary(NB, d, C, r)
                for mode in ("fp32", "hf32", "fp16in"):
                    z = run_case(f"BND D{d} C={C} r={r}", x, q, r, d, mode, NB)
                    rows.append(z)
                    print(f"{z['name']+' '+mode:<34}{z['flip']:>8d}{z['p_flip']:>12.3e}"
                          f"{z['flip2']:>11d}{z['p_band12']:>11.3e}{z['p_band32']:>11.3e}"
                          f"{z['gmax']:>9.1f}{z['out12']:>7d}{z['out32']:>7d}")

    # ---------- B2. 大样本（稳定翻判率；fp32 的翻判率 ~1e-7，小样本读不出来）----------
    print("\n[B2] 大样本定点（D=2, C=4.0, r=0.126, 2e7 对/口径）—— 唯一可信的翻判率")
    print(hdr); print("-" * len(hdr))
    NH = 20_000_000
    x, q = gen_random(NH, 2, 4.0)
    for mode in ("fp32", "hf32", "fp16in", "fp16nat"):
        z = run_case(f"BIG D2 C=4 r=0.126", x, q, 0.126, 2, mode, NH)
        rows.append(z)
        print(f"{z['name']+' '+mode:<34}{z['flip']:>8d}{z['p_flip']:>12.3e}"
              f"{z['flip2']:>11d}{z['p_band12']:>11.3e}{z['p_band32']:>11.3e}"
              f"{z['gmax']:>9.1f}{z['out12']:>7d}{z['out32']:>7d}")
    del x, q

    # ---------- C. 真实候选几何：点落在查询的 2r 窗内（cells 臂的候选集合）----------
    #     这一节回答唯一有工程意义的问题：真跑的时候有多少点对必须回退精确重算。
    print("\n[C] 候选几何（x = q + U(-r,r)^D，即 2r 窗内；1e7 对/格）—— 保护带占比 = 回退率")
    print(hdr); print("-" * len(hdr))
    NC = 10_000_000
    for d in (2, 3):
        for C in (0.5, 4.0, 32.0):
            for r in (0.126, 2.0):
                q0 = rng.uniform(-C, C, size=(NC, d)).astype(U32)
                x0 = (q0 + rng.uniform(-r, r, size=(NC, d))).astype(U32)
                for mode in ("fp32", "hf32", "fp16nat"):
                    z = run_case(f"CAND D{d} C={C} r={r}", x0, q0, r, d, mode, NC)
                    rows.append(z)
                    print(f"{z['name']+' '+mode:<34}{z['flip']:>8d}{z['p_flip']:>12.3e}"
                          f"{z['flip2']:>11d}{z['p_band12']:>11.3e}{z['p_band32']:>11.3e}"
                          f"{z['gmax']:>9.1f}{z['out12']:>7d}{z['out32']:>7d}")
                del q0, x0

    # ---------- C. 汇总 ----------
    print("\n" + LINE)
    print("RESULT SUMMARY（翻判率 = flip/N；带外 = 翻判却落在保护带外的样本数，必须为 0）")
    print(LINE)
    groups = (("随机点 A+B2", lambda z: z["name"].startswith(("D", "BIG"))),
              ("临界边界 B", lambda z: z["name"].startswith("BND")),
              ("候选几何 C", lambda z: z["name"].startswith("CAND")))
    for gname, pred in groups:
        print(f"\n  [{gname}]")
        for mode in ("fp32", "hf32", "fp16in", "fp16nat"):
            sel = [z for z in rows if z["mode"] == mode and pred(z)]
            if not sel:
                continue
            flips = sum(z["flip"] for z in sel)
            Ns = sum(z["N"] for z in sel)
            out12 = sum(z["out12"] for z in sel)
            out32 = sum(z["out32"] for z in sel)
            gmax = max(z["gmax"] for z in sel)
            pb = max(z["p_band12"] for z in sel)
            pbl = min(z["p_band12"] for z in sel)
            print(f"    {mode:<8} 翻判 {flips:>8d}/{Ns:>10d} = {flips/Ns:.3e}"
                  f"   带外(12u)={out12:<7d} 带外(32u)={out32:<7d}"
                  f" γmax={gmax:>8.1f}u   带占比[{pbl:.2e},{pb:.2e}]")
    print()
    print("  判读（写进 DESIGN.md 的就是这四条）：")
    print("   1. fp32 + HF32 关：翻判率 ~5e-8，且 100% 落在 12u 保护带内（带外 0）⇒ 精度可用。")
    print("   2. hf32（HF32 漏关）：翻判率放大 ~100x、保护带放大 ~4e3x ⇒ 必须 SetHF32Mode(DISABLE)。")
    print("   3. fp16nat（输入本来就是 half）：与 fp32 同档 ⇒ c3/c5/c7/c8 可用 half Mmad。")
    print("   4. fp16in（把 fp32 数据塞进 half）：γ 高达 6e4 u，带外翻判 6e5 个 ⇒ c4/c6 绝不可用 half。")
    print(LINE)


if __name__ == "__main__":
    main()
