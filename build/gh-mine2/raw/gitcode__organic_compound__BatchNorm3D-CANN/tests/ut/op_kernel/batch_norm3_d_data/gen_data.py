#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""BatchNorm3D golden 数据生成器（参数化多用例）

生成产物（当前目录）：
  cases.txt                        用例清单：name dtype n c d h w eps blocks ubFactor
  {name}_input_x.bin               x（case dtype）
  {name}_input_scale.bin           scale（float32）
  {name}_input_offset.bin          offset（float32）
  {name}_golden_0.bin              y（case dtype，与 x 同 dtype）
  {name}_golden_1.bin              save_mean（float32）
  {name}_golden_2.bin              save_variance（float32，有偏估计）

参考实现与题面一致：fp32 域统计、两遍法（np.mean/np.var，ddof=0 有偏）、
y 最后 cast 回 x dtype。方差为 0 的通道 golden 与实现共同走 sqrt(eps) 路径。
"""

import os
import glob
import numpy as np


def impl(x, scale, offset, epsilon=1e-5):
    """BatchNorm3D golden 实现（训练模式，有偏方差）。"""
    orig_dtype = x.dtype
    N, C = x.shape[0], x.shape[1]

    x32 = x.astype(np.float32)
    scale32 = scale.astype(np.float32).reshape(1, C, 1, 1, 1)
    offset32 = offset.astype(np.float32).reshape(1, C, 1, 1, 1)

    # 沿 (N, D, H, W) 归约，每个通道独立统计
    mean = x32.mean(axis=(0, 2, 3, 4), keepdims=True)       # (1, C, 1, 1, 1)
    var = x32.var(axis=(0, 2, 3, 4), keepdims=True)         # (1, C, 1, 1, 1) 有偏

    y = (x32 - mean) / np.sqrt(var + epsilon) * scale32 + offset32

    if orig_dtype == np.float16:
        y_np = y.astype(np.float16)
    else:
        y_np = y.astype(np.float32)

    mean_np = mean.reshape(C).astype(np.float32)
    var_np = var.reshape(C).astype(np.float32)

    return y_np, mean_np, var_np


def gen_case(case, rng):
    """按 case 配置生成输入与 golden。"""
    n, c, d, h, w = case["shape"]
    dtype = np.float16 if case["dtype"] == "float16" else np.float32
    mode = case.get("mode", "random")

    if mode == "allones":
        x = np.ones((n, c, d, h, w), dtype=np.float32)
    elif mode == "random":
        x = rng.standard_normal((n, c, d, h, w)).astype(np.float32)
    elif mode == "zero_var_channels":
        # 通道 0 全 1、通道 1 全 -2.5（方差 0），其余通道随机
        x = rng.standard_normal((n, c, d, h, w)).astype(np.float32)
        x[:, 0, :, :, :] = 1.0
        if c > 1:
            x[:, 1, :, :, :] = -2.5
    elif mode == "large_mean_small_var":
        # 大均值小方差：验证中心化两遍统计与中心化 pass3（安全网用例）。
        # 注意均值不能取太大（如 1000）：mean 的 1-ulp 舍入差经 invStd 放大后
        # 会超 fp32 atol，这是任何正确实现（含 numpy 之外的归约顺序）都无法避免的
        # 固有极限；10/0.1 = 100 倍仍然足以触发 sumsq 抵消与 x*a+b 相消缺陷。
        x = (10.0 + 0.1 * rng.standard_normal((n, c, d, h, w))).astype(np.float32)
    else:
        raise ValueError("unknown mode: %s" % mode)

    scale = case.get("scale", "ones")
    if scale == "ones":
        s = np.ones(c, dtype=np.float32)
    else:  # random
        s = (0.5 + rng.random(c)).astype(np.float32)

    offset = case.get("offset", "ones")
    if offset == "ones":
        o = np.ones(c, dtype=np.float32)
    else:  # random
        o = (rng.standard_normal(c)).astype(np.float32)

    eps = case.get("eps", 1e-5)

    golden = impl(x.astype(dtype), s, o, eps)
    return x.astype(dtype), s, o, golden


def default_ub_factor(shape, dtype):
    """与 op_host tiling 相同的 ubFactor 公式（faker 环境 262144B UB 对应值）。

    真机 UB 192KB 时公式相同、仅 aligned 值不同；这里让 kernel UT 与 host 公式
    保持一致（对 dhw 较小的用例 ubFactor=dhw，单 tile）。
    """
    n, c, d, h, w = shape
    dhw = d * h * w
    per_elem = 20 if dtype == "float16" else 24
    avail = 262144 * 70 // 100 - 1024
    aligned = (avail // per_elem // 64) * 64
    return min(aligned, dhw)


# ---------------------------------------------------------------------------
# 必测用例矩阵（docs/spec.md §10 + 边界补充）
# blocks 与 ubFactor 用于 kernel UT 手工构造 tilingData；
# ubFactor 为 None 时按 host 公式（=dhw，单 tile）
# ---------------------------------------------------------------------------
CASES = [
    # 1. 小规模 fp32，全 1（方差 0 全通道，y == offset 天然覆盖）
    {"name": "fp32_small_allones", "dtype": "float32", "shape": (1, 4, 2, 2, 2),
     "mode": "allones", "scale": "ones", "offset": "ones", "eps": 1e-5, "blocks": 1},
    # 2. 中等规模 fp32 随机 + 非 1/0 scale/offset，ubFactor=100 不整除 DHW=512（尾块）
    {"name": "fp32_mid_random", "dtype": "float32", "shape": (2, 32, 8, 8, 8),
     "mode": "random", "scale": "random", "offset": "random", "eps": 1e-5, "blocks": 4, "ubFactor": 100},
    # 3. 真实场景 fp32（约 1M 元素，多核 blocks=20）
    {"name": "fp32_real", "dtype": "float32", "shape": (8, 512, 4, 8, 8),
     "mode": "random", "scale": "random", "offset": "random", "eps": 1e-5, "blocks": 20},
    # 4. fp16 典型 shape 随机
    {"name": "fp16_mid_random", "dtype": "float16", "shape": (2, 32, 8, 8, 8),
     "mode": "random", "scale": "random", "offset": "random", "eps": 1e-5, "blocks": 4},
    # 5. C=10 不被核数 4 整除（核 0-2 各 3 通道，核 3 处理 1 通道）
    {"name": "fp32_c_nondiv", "dtype": "float32", "shape": (4, 10, 3, 5, 4),
     "mode": "random", "scale": "random", "offset": "random", "eps": 1e-5, "blocks": 4},
    # 6. fp16 非对齐：DHW=15（30B 非 32B 对齐）+ ubFactor=16 > DHW 由 kernel 截断；再补 45/16 尾块场景
    {"name": "fp16_tail_unaligned", "dtype": "float16", "shape": (2, 3, 1, 3, 5),
     "mode": "random", "scale": "random", "offset": "random", "eps": 1e-5, "blocks": 3, "ubFactor": 16},
    # 7. 方差 0 通道 + 非 1/0 scale/offset（y == offset 断言场景）
    {"name": "fp32_zero_var_ch", "dtype": "float32", "shape": (2, 4, 3, 3, 3),
     "mode": "zero_var_channels", "scale": "random", "offset": "random", "eps": 1e-5, "blocks": 2},
    # 8. 大均值小方差（中心化两遍统计安全网）
    {"name": "fp32_large_mean_small_var", "dtype": "float32", "shape": (2, 4, 8, 8, 8),
     "mode": "large_mean_small_var", "scale": "random", "offset": "random", "eps": 1e-5, "blocks": 4},
    # 9. fp16 极小 epsilon
    {"name": "fp16_tiny_eps", "dtype": "float16", "shape": (2, 4, 2, 4, 4),
     "mode": "random", "scale": "random", "offset": "random", "eps": 1e-7, "blocks": 2},
    # 10. fp16 小规模全 1（fp16 方差 0 路径）
    {"name": "fp16_small_allones", "dtype": "float16", "shape": (1, 4, 2, 2, 2),
     "mode": "allones", "scale": "ones", "offset": "ones", "eps": 1e-5, "blocks": 1},
    # 11. fp32 单通道多 tile 循环（ubFactor=16 整除 DHW=64 的多 tile 场景）
    {"name": "fp32_multitile", "dtype": "float32", "shape": (2, 1, 4, 4, 4),
     "mode": "random", "scale": "random", "offset": "random", "eps": 1e-5, "blocks": 1, "ubFactor": 16},
]


def main():
    for f in glob.glob("*.bin"):
        os.remove(f)

    rng = np.random.default_rng(20260913)
    manifest_lines = []
    for case in CASES:
        name = case["name"]
        dtype = case["dtype"]
        shape = case["shape"]
        n, c, d, h, w = shape
        blocks = case.get("blocks", 1)
        ub_factor = case.get("ubFactor")
        if ub_factor is None:
            ub_factor = default_ub_factor(shape, dtype)

        x, scale, offset, (y, mean, var) = gen_case(case, rng)

        x.tofile(f"{name}_input_x.bin")
        scale.tofile(f"{name}_input_scale.bin")
        offset.tofile(f"{name}_input_offset.bin")
        y.tofile(f"{name}_golden_0.bin")
        mean.tofile(f"{name}_golden_1.bin")
        var.tofile(f"{name}_golden_2.bin")

        manifest_lines.append(f"{name} {dtype} {n} {c} {d} {h} {w} {case['eps']!r} {blocks} {ub_factor}")

    with open("cases.txt", "w") as f:
        f.write("\n".join(manifest_lines) + "\n")

    print(f"生成完成: {len(CASES)} 个用例 -> cases.txt")


if __name__ == "__main__":
    main()
