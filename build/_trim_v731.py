# -*- coding: utf-8 -*-
"""压 v731 的注释（保机制、去铺陈），把 Δ 从 +545 B 再往下压。"""
import io, hashlib

p = r"ops\radius\v731-qcells-ncfromm\op_kernel\radius.cpp"
txt = io.open(p, encoding="utf-8", newline="").read()
assert "\r\n" not in txt

old = ("    //   [v731 · 本包唯一变量] 格数由 m 推。点重扫遍数 = 格数（每格一块，块 512）⇒ 格数越小遍数越少；\n"
       "    //   但格越小包围盒越大、精确阶段候选 ∝ n/nc。两边都不亏的取法是「每格刚好塞进一块」：\n"
       "    //     nc = 最小的 2 的幂 ≥ m/512，夹在 [16,128]（v725 已证 256 格 +22% ⇒ 上限 128）。\n")
new = ("    //   [v731] 格数由 m 推：遍数 = 格数（每格一块），但候选 ∝ n/nc ⇒ 取「每格刚好一块」，\n"
       "    //   nc = 最小 2 的幂 ≥ m/512，夹 [16,128]（v725 已证 256 格 +22%）。\n")
assert txt.count(old) == 1
txt = txt.replace(old, new)

old2 = ("    // 每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）；表按 nc=16/32/64/128 排。\n")
new2 = ("    // width ≤ 16（`freq[16]` 用 b ≤ width−1）；表按 nc=16/32/64/128 排。\n")
assert txt.count(old2) == 1
txt = txt.replace(old2, new2)

io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v730 = 159910, Δ=%+d)" % (len(raw) - 159910))
