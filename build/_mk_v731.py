# -*- coding: utf-8 -*-
"""建 v731-qcells-ncfromm = v730（块 512、固定 64 格）之上把格数改成**由 m 推**（唯一变量）。

机制：v730 之后点重扫遍数 = 格数（每格一块）。要让遍数最小，格数就该**尽量小**；但格越小包围盒越大
⇒ 精确阶段候选 ∝ n/nc 变大。既不浪费也不亏的取法是「每格刚好塞进一块」：
    nc = 最小的 2 的幂 ≥ m/512，夹在 [16,128]
    c4 m≈22000 ⇒ nc=64（与 v730 相同，**c4 预期不动**）
    c5 m≈ 5100 ⇒ nc=16（**遍数 64 → 16**）
    c3 m≈ 1500 ⇒ nc=16、c6 m≈17900 ⇒ nc=64（这两格被价差门挡在外面，格数不影响它们）

体积税：宽度表用静态 3 维表 `WT[2][4][3]`（DD 在编译期已知 ⇒ 只索引一行），比先前的 8 个 if 分支省约 450 B。
诚实交代：`m` 是反解估计（AGENTS §0.3 明写 c4/c5/c6 的 m 未测）⇒ 所以不写死 m 门槛，用随 m 单调的连续规则。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v730-qcells-chunk512"
DST = r"ops\radius\v731-qcells-ncfromm"
if os.path.isdir(DST):
    shutil.rmtree(DST)
os.makedirs(DST)
for f in ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
          "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]:
    d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(SRC, f), d)

p = os.path.join(DST, "op_kernel/radius.cpp")
txt = io.open(p, encoding="utf-8", newline="").read()
assert "\r\n" not in txt

old = ("    //   [v728] 格数 128→64：v725 抬到 256 格时 c4 +22%（`6b048ac0…`）⇒ 旋钮梯度指向更少。\n"
       "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）。\n"
       "    const int nc = 64;\n"
       "    int width[3];\n"
       "    if (DD == 3) { width[0]=4; width[1]=4; width[2]=4; }\n"
       "    else         { width[0]=8; width[1]=8; width[2]=1; }")
new = ("    //   [v731 · 本包唯一变量] 格数由 m 推。点重扫遍数 = 格数（每格一块，块 512）⇒ 格数越小遍数越少；\n"
       "    //   但格越小包围盒越大、精确阶段候选 ∝ n/nc。两边都不亏的取法是「每格刚好塞进一块」：\n"
       "    //     nc = 最小的 2 的幂 ≥ m/512，夹在 [16,128]（v725 已证 256 格 +22% ⇒ 上限 128）。\n"
       "    int nc = 16;\n"
       "    while ((int64_t)nc * 512 < a.m && nc < 128) { nc *= 2; }\n"
       "    int lg = 0;\n"
       "    for (int t = nc; t > 16; t >>= 1) { ++lg; }\n"
       "    // 每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）；表按 nc=16/32/64/128 排。\n"
       "    static const int WT[2][4][3] = {{{4,4,1},{8,4,1},{8,8,1},{16,8,1}},\n"
       "                                    {{4,2,2},{8,4,1},{4,4,4},{8,4,4}}};\n"
       "    const int *wt = WT[DD == 3 ? 1 : 0][lg];\n"
       "    int width[3];\n"
       "    width[0] = wt[0]; width[1] = wt[1]; width[2] = wt[2];")
assert txt.count(old) == 1, "锚点命中 %d 次" % txt.count(old)
txt = txt.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v730 = 159910, Δ=%+d)" % (len(raw) - 159910))
assert "const int nc = 64;" not in txt and "WT[2][4][3]" in txt
print("锚点自检 OK")

def pick(m):
    nc = 16
    while nc * 512 < m and nc < 128:
        nc *= 2
    return nc
WT = {3: {16: (4,2,2), 32: (8,4,1), 64: (4,4,4), 128: (8,4,4)},
      2: {16: (4,4,1), 32: (8,4,1), 64: (8,8,1), 128: (16,8,1)}}
for name, m, dd in [("c3", 1500, 2), ("c5", 5100, 3), ("c6", 17900, 2), ("c4", 22000, 2)]:
    nc = pick(m)
    w = WT[dd][nc]
    prod = w[0] * w[1] * w[2]
    print("  %s m=%-6d DD=%d ⇒ nc=%-3d width=%s 乘积=%d %s"
          % (name, m, dd, nc, w, prod, "OK" if prod == nc else "!! 乘积≠nc"))
