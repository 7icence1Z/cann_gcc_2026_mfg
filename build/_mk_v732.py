# -*- coding: utf-8 -*-
"""建 v732-qcells-nc80 = v730（块 512、64 格）之上把格数 64 → 80，并把格号→核的映射从
`(cell*53)&(nc-1)`（要求 2 的幂）换成 `cell*m/nc`（任意格数都能整除配平）。

依据是 v731 的实测（sid `6b04ade885ad43bbe0dffe79`，c5 **391 → 939 µs**，939/391 = 2.40 ≈ 40/16）：
`RadiusCellRows` 之后每格由 `ticket = ((cell*53)&(nc-1))*m/nc` 落到**某一个核**的查询区间里，
`if (ticket<qs0 || ticket>=qs1) continue;` ⇒ **一格只由一个核整块处理** ⇒ 并行度 = 格数（上限 40 核）。
    nc=16 ⇒ 16 核干活 ⇒ 关键路径 n/16（实测 2.5×，对上）
    nc=32 ⇒ 32 核，每核 1 格 ⇒ n/32
    nc=64 ⇒ 24 核各 2 格、16 核各 1 格 ⇒ **关键路径 2·n/64 = n/32**（和 32 格一样，白瞎一半格）
    nc=80 ⇒ 40 核 × 2 格 ⇒ **关键路径 2·n/80 = n/40**（比 n/32 快 25%）+ 格更小 ⇒ 精确阶段每核 mn/3200（vs mn/2048，少 36%）
代价：`RadiusCellRows` 的调用次数 = 轮数 × 格数，64→80 ⇒ +25%（c4 三 8192-轮 ⇒ 192→240 次）。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v730-qcells-chunk512"
DST = r"ops\radius\v732-qcells-nc80"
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
    ("    //   [v728] 格数 128→64：v725 抬到 256 格时 c4 +22%（`6b048ac0…`）⇒ 旋钮梯度指向更少。\n"
     "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）。\n"
     "    const int nc = 64;\n"
     "    int width[3];\n"
     "    if (DD == 3) { width[0]=4; width[1]=4; width[2]=4; }\n"
     "    else         { width[0]=8; width[1]=8; width[2]=1; }",
     "    //   [v732] 格数 64→80：**一格只由一个核整块处理**（见下面 ticket 行）⇒ 并行度 = 格数。\n"
     "    //   64 格在 40 核上 ⇒ 24 核干 2 格 ⇒ 关键路径 2n/64 = n/32；80 = 40×2 ⇒ 每核 2 格 ⇒ n/40（快 25%），\n"
     "    //   且格更小 ⇒ 精确阶段每核工作量 mn/3200（64 格时 mn/2048）。v731 的 c5 391→939 就是掉核的直接证据。\n"
     "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）；80 = 5×4×4（DD=3）/ 16×5×1（DD=2）。\n"
     "    const int nc = 80;\n"
     "    int width[3];\n"
     "    if (DD == 3) { width[0]=5; width[1]=4; width[2]=4; }\n"
     "    else         { width[0]=16; width[1]=5; width[2]=1; }"),
    ("        int64_t ticket=((cell*53)&(nc-1))*a.m/nc;",
     "        int64_t ticket=(int64_t)cell*a.m/nc;   // [v732] 不再要求 2 的幂：cell 均匀切查询区间"),
]
for old, new in edits:
    assert txt.count(old) == 1, "锚点命中 %d 次" % txt.count(old)
    txt = txt.replace(old, new)

io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v730 = 159910, Δ=%+d)" % (len(raw) - 159910))
assert "const int nc = 80;" in txt and "&(nc-1)" not in txt
print("锚点自检 OK")

# 模拟一遍「格 → 核」的负载分布，确认配平（40 核、m 与 c4/c5 一致）
for name, m in [("c4", 22000), ("c5", 5100)]:
    for nc in (64, 80):
        # 旧映射
        oldcnt = [0] * 40
        for cell in range(nc):
            t = ((cell * 53) & (nc - 1)) * m // nc
            oldcnt[min(39, t * 40 // m)] += 1
        newcnt = [0] * 40
        for cell in range(nc):
            t = cell * m // nc
            newcnt[min(39, t * 40 // m)] += 1
        print("  %s nc=%-3d 旧映射 每核格数 max=%d (分布 %s)" % (name, nc, max(oldcnt), sorted(set(oldcnt))))
        print("  %s nc=%-3d 新映射 每核格数 max=%d (分布 %s)" % (name, nc, max(newcnt), sorted(set(newcnt))))
