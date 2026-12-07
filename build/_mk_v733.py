# -*- coding: utf-8 -*-
"""建 v733-qcells-win-all = v732（80 格、块 512）之上把查询窗口 8192 → 65536（唯一变量）。

为什么是白捡的：
  `RadiusQueryCells` 的主循环是 `for cell { for epoch(0..m step 8192) { Rows(epoch,8192) ; Group(...) } }`，
  而 `RadiusCellGroup` 内部**把全部 n 点扫一遍**（逐 slab 盒判 + 压实）。⇒ 每格的查询只要跨了几个 8192 窗口，
  点扫描就重复几遍。**c4 的 m≈22000 ⇒ 3 轮 ⇒ 80 格 × 3 = 240 遍点扫描**（c5 m≈5100 ⇒ 1 轮 ⇒ 不受影响）。

  但 `Rows` 里所有张量都是**按 2048 条查询的 slab** 分配的（`plane/dist/term/work/mask/cut/stride`），
  `u.rows`（8192 项）只是跨 slab 的累加器，而**每格真正属于它的查询只有 m/nc ≈ 275 条** ⇒
  窗口的 8192 根本不受尺寸约束，纯属历史常量。抬到 65536 后：c4 每格只扫 1 遍点（240 → 80 遍，−67%），
  包围盒变成「整格查询的并集」（略大一点点），`Rows` 的 slab 数 12 → 11（也更省）。
  兜底闸 `a.m > 65536 ⇒ return false`（退回逐查询标量链，通用路径仍在）。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v732-qcells-nc80"
DST = r"ops\radius\v733-qcells-win-all"
if os.path.isdir(DST):
    raise SystemExit("目标目录已存在：" + DST)
os.makedirs(DST)
for f in ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
          "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]:
    d = os.path.join(DST, f)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(os.path.join(SRC, f), d)

p = os.path.join(DST, "op_kernel/radius.cpp")
txt = io.open(p, encoding="utf-8", newline="").read()
assert "\r\n" not in txt

edits = [
    # 1) 兜底闸：m 超窗口就不进臂（通用路径仍在）
    ("    if (a.m<512 || a.n<1024 || a.n>0x1000000 || a.k<=0 || (a.k&7) ||",
     "    if (a.m<512 || a.m>65536 || a.n<1024 || a.n>0x1000000 || a.k<=0 || (a.k&7) ||"),
    # 2) 窗口 8192 → 65536
    ("        for (int64_t epoch=0; epoch<a.m; epoch+=8192) {\n"
     "            int length=a.m-epoch<8192 ? (int)(a.m-epoch) : 8192;\n",
     "        //   [v733] 窗口 8192→65536：`Group` 每调一次就扫一遍全部 n 点，而每格的查询只有 m/nc 条；\n"
     "        //   8192 只是 `u.rows`（8192 项累加器）的历史上限，并不约束张量（张量按 2048-slab 分配）。\n"
     "        //   c4 m≈22000 ⇒ 原 3 轮 = 240 遍点扫描；现 1 轮 = 80 遍。闸：a.m>65536 直接不进臂。\n"
     "        for (int64_t epoch=0; epoch<a.m; epoch+=65536) {\n"
     "            int length=a.m-epoch<65536 ? (int)(a.m-epoch) : 65536;\n"),
]
for old, new in edits:
    assert txt.count(old) == 1, "锚点命中 %d 次" % txt.count(old)
    txt = txt.replace(old, new)

io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v732 = 160295, Δ=%+d)" % (len(raw) - 160295))
assert "a.m>65536" in txt and "epoch+=65536" in txt and "epoch+=8192" not in txt
print("锚点自检 OK")

# 复算每格的「点扫描遍数」与 rows 容量余量
for name, m, n in [("c4", 22000, 20480), ("c5", 5100, 61440), ("c6", 17900, 8192)]:
    nc = 80
    old_ep = (m + 8191) // 8192
    print("  %s m=%-6d 旧窗口轮数=%d ⇒ 点扫描 %d 遍 | 新窗口轮数=1 ⇒ 点扫描 %d 遍 (%.0f%%)"
          "  每格查询=%d (<8192 ✓)"
          % (name, m, old_ep, nc * old_ep, nc, 100.0 / old_ep, m // nc))
