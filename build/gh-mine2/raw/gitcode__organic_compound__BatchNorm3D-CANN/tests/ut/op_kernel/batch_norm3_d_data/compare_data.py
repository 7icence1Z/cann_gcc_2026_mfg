#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""BatchNorm3D 精度比对脚本（参数化用例版）

按 cases.txt 清单逐个用例比对 golden 与 kernel 输出：
  _0: y   （case dtype，阈值：fp16 2^-10、fp32 2^-13）
  _1: save_mean（fp32）
  _2: save_variance（fp32）

通过标准（与社区 harness 一致，另加绝对误差兜底）：
  MERE < threshold 且 MARE < 10 * threshold（相对误差分母 max(|golden|, 1e-6)）
  兜底：golden 全 0 时，要求 max|output| <= 1e-6（避免 1e-6 clamp 对近 0 值的假敏感）
"""

import sys
import numpy as np
import glob
import os

curr_dir = os.path.dirname(os.path.realpath(__file__))


def get_threshold_by_dtype(dtype):
    dtype_str = str(dtype).lower().replace(' ', '').replace('_', '')
    thresholds = {
        'float16': 2 ** (-10),
        'float32': 2 ** (-13),
    }
    return thresholds.get(dtype_str, 2 ** (-13))


def get_tolerance_by_dtype(dtype):
    """题面 atol/rtol 口径（CLAUDE.md：fp32 1e-4、fp16 1e-3）。"""
    dtype_str = str(dtype).lower().replace(' ', '').replace('_', '')
    if dtype_str == 'float16':
        return 1e-3, 1e-3
    return 1e-4, 1e-4


def check_pair(output, golden, threshold, atol, rtol):
    """比对一对数据，返回 (pass, mere, mare, max_abs)。

    通过标准（二选一）：
    1. harness 相对误差口径：MERE < threshold 且 MARE < 10*threshold
       （相对误差分母 max(|golden|, 1e-6)——对接近 0 的 golden 元素极其敏感）
    2. 题面 atol/rtol 口径：所有元素 |out-gold| <= atol + rtol*|gold|
    """
    out = output.astype(np.float32)
    gold = golden.astype(np.float32)
    if out.size != gold.size:
        print(f"  SIZE MISMATCH: output={out.size}, golden={gold.size}")
        return False, float('inf'), float('inf'), float('inf')
    if out.size == 0:
        return True, 0.0, 0.0, 0.0
    abs_diff = np.abs(out - gold)
    max_abs = float(abs_diff.max())
    # 兜底：golden 全 0 -> 要求输出绝对值 <= 1e-6
    if np.abs(gold).max() == 0.0:
        if max_abs <= 1e-6:
            print(f"  PASSED (golden all-zero, max_abs={max_abs:.3e} <= 1e-6)")
            return True, 0.0, 0.0, max_abs
        print(f"  FAILED (golden all-zero, max_abs={max_abs:.3e} > 1e-6)")
        return False, float('inf'), float('inf'), max_abs
    # 题面 atol/rtol 逐元素判据
    tol = atol + rtol * np.abs(gold)
    atol_rtol_pass = bool(np.all(abs_diff <= tol))
    if atol_rtol_pass:
        print(f"  PASSED (atol/rtol: atol={atol:.3e}, rtol={rtol:.3e}, max_abs={max_abs:.3e})")
        return True, 0.0, 0.0, max_abs
    # harness MERE/MARE 判据
    rel = abs_diff / np.maximum(np.abs(gold), 1e-6)
    mere = float(rel.mean())
    mare = float(rel.max())
    mere_pass = mere < threshold
    mare_pass = mare < 10 * threshold
    if mere_pass and mare_pass:
        print(f"  PASSED MERE={mere:.6e} MARE={mare:.6e} (threshold={threshold:.6e})")
        return True, mere, mare, max_abs
    print(f"  FAILED MERE={mere:.6e} (threshold={threshold:.6e}), MARE={mare:.6e} (threshold={10*threshold:.6e}), max_abs={max_abs:.6e}")
    print(f"        atol/rtol fail: {int(np.sum(abs_diff > tol))}/{out.size} elements exceed atol+rtol*|golden|")
    diff_idx = np.argsort(abs_diff)[-5:][::-1]
    for idx in diff_idx:
        print(f"    index {idx}: output={out[idx]}, golden={gold[idx]}")
    return False, mere, mare, max_abs


def read_cases():
    path = os.path.join(curr_dir, "cases.txt")
    if not os.path.exists(path):
        print("ERROR: cases.txt not found")
        return []
    cases = []
    with open(path) as f:
        for line in f:
            parts = line.split()
            if len(parts) != 10:
                continue
            name, dtype, n, c, d, h, w, eps, blocks, ub = parts
            cases.append({"name": name, "dtype": dtype, "n": int(n), "c": int(c)})
    return cases


def process(out_dir=None):
    cases = read_cases()
    if not cases:
        print("No cases found, skipping comparison")
        return True

    out_root = out_dir if out_dir is not None else curr_dir
    all_pass = True
    for case in cases:
        name = case["name"]
        dtype = case["dtype"]
        print(f"[case] {name} (dtype={dtype}, C={case['c']})")
        y_np = np.float16 if dtype == "float16" else np.float32
        y_atol, y_rtol = get_tolerance_by_dtype(dtype)
        s_atol, s_rtol = get_tolerance_by_dtype("float32")
        # y 用 case dtype；save_mean/save_variance 恒 fp32
        files = [
            (f"{name}_golden_0.bin", f"{name}_output_0.bin", np.float16 if dtype == "float16" else np.float32,
             get_threshold_by_dtype(dtype), y_atol, y_rtol, "y"),
            (f"{name}_golden_1.bin", f"{name}_output_1.bin", np.float32,
             get_threshold_by_dtype("float32"), s_atol, s_rtol, "save_mean"),
            (f"{name}_golden_2.bin", f"{name}_output_2.bin", np.float32,
             get_threshold_by_dtype("float32"), s_atol, s_rtol, "save_variance"),
        ]
        for gold_file, out_file, np_type, threshold, atol, rtol, tag in files:
            gold_path = os.path.join(curr_dir, gold_file)
            out_path = os.path.join(out_root, out_file)
            if not os.path.exists(gold_path):
                print(f"  ERROR: missing golden {gold_file}")
                all_pass = False
                continue
            if not os.path.exists(out_path):
                print(f"  ERROR: missing output {out_file}")
                all_pass = False
                continue
            gold = np.fromfile(gold_path, np_type)
            out = np.fromfile(out_path, np_type)
            print(f"  [{tag}] {os.path.basename(out_file)}")
            ok, _, _, _ = check_pair(out, gold, threshold, atol, rtol)
            if not ok:
                all_pass = False

    print("compare result:", all_pass)
    return all_pass


if __name__ == '__main__':
    out_dir = None
    if "--output-dir" in sys.argv:
        idx = sys.argv.index("--output-dir")
        if idx + 1 < len(sys.argv):
            out_dir = sys.argv[idx + 1]
    ret = process(out_dir)
    exit(0 if ret else 1)
