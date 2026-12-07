# -*- coding: utf-8 -*-
"""建 v734-qcells-nc40 = v733 之上格数 80 → 40（唯一变量）。

理由（**实测单调性**，不是模型）：`RadiusCellGroup` 每调一次就把**全部 n 点**扫一遍，而一个核要处理
`格数/40` 个格 ⇒ **每核的全点扫描遍数 = ceil(nc/40)**。今天测到的曲线：

| nc | 每核格数 | c4 µs | c5 µs |
|---|---|---|---|
| 16 | 1（但 24 核闲置） | — | **939.428** |
| 64 | {1,2} ⇒ 2 | 834.957 | 391.333 |
| 80 | 2 | 757.915 → 655.416(修窗口后) | 367.914 → 371.144 |
| **40（本包）** | **1** | ? | ? |

⇒ nc=40 是「40 核各 1 格」的唯一取值：每核只扫 1 遍（nc=80 是 2 遍），代价是候选 `n/nc` 翻倍
（c5 候选 768 → 1536、c4 候选 256 → 512）⇒ 精确项大约翻倍（c5 14 → 28、c4 33 → 66）。
预期：**c5 扫描 225 → ~113 ⇒ c5 ≈ 259 µs（−30%）**；c4 `F` 占 87%，扫描 51 → 26 而精确 33 → 66 ⇒ 大约打平。
宽度：40 = 8×5×1（DD=2）/ 5×4×2（DD=3），每维 ≤ 16 ✓。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v733-qcells-win-all"
DST = r"ops\radius\v734-qcells-nc40"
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

old = ("    //   [v732] 格数 64→80：**一格只由一个核整块处理**（见下面 ticket 行）⇒ 并行度 = 格数。\n"
       "    //   64 格在 40 核上 ⇒ 24 核干 2 格 ⇒ 关键路径 2n/64 = n/32；80 = 40×2 ⇒ 每核 2 格 ⇒ n/40（快 25%），\n"
       "    //   且格更小 ⇒ 精确阶段每核工作量 mn/3200（64 格时 mn/2048）。v731 的 c5 391→939 就是掉核的直接证据。\n"
       "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）；80 = 5×4×4（DD=3）/ 16×5×1（DD=2）。\n"
       "    const int nc = 80;\n"
       "    int width[3];\n"
       "    if (DD == 3) { width[0]=5; width[1]=4; width[2]=4; }\n"
       "    else         { width[0]=16; width[1]=5; width[2]=1; }")
new = ("    //   [v734] 格数 80→40：一格整块只由一个核处理（并行度 = 格数），而每处理一格就要**扫一遍全部 n 点**\n"
       "    //   ⇒ 每核的全点扫描遍数 = ceil(nc/40)。80 格 = 40 核各 2 格 = 2 遍；**40 格 = 各 1 格 = 1 遍**。\n"
       "    //   代价：候选 n/nc 翻倍 ⇒ 精确项约翻倍；c4 的 F 已占 87%，对它大约打平。\n"
       "    //   实测曲线：nc=16 ⇒ 24 核闲置（c5 939）| 64 ⇒ 2 遍 | 80 ⇒ 2 遍 | 本包 40 ⇒ 1 遍。\n"
       "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）；40 = 5×4×2（DD=3）/ 8×5×1（DD=2）。\n"
       "    const int nc = 40;\n"
       "    int width[3];\n"
       "    if (DD == 3) { width[0]=5; width[1]=4; width[2]=2; }\n"
       "    else         { width[0]=8; width[1]=5; width[2]=1; }")
assert txt.count(old) == 1
txt = txt.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v733 = 160549, Δ=%+d)" % (len(raw) - 160549))
assert "const int nc = 40;" in txt
print("锚点自检 OK")

# 配平复算（40 格 / 40 核）与候选量
NCORE = 40
for name, m, n in [("c4", 22000, 20480), ("c5", 5100, 61440)]:
    nc = 40
    edges = [j * m // NCORE for j in range(NCORE)] + [m]
    cnt = [0] * NCORE
    for cell in range(nc):
        t = cell * m // nc
        for j in range(NCORE):
            if edges[j] <= t < edges[j + 1]:
                cnt[j] += 1
                break
    print("  %s nc=40 每核格数 max=%d 分布=%s  每核全点扫描 %d 遍  精确候选≈n/nc=%d"
          % (name, max(cnt), sorted(set(cnt)), max(cnt), n // nc))
