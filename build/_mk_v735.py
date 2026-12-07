# -*- coding: utf-8 -*-
"""建 v735-qcells-ncby-n = v734 之上把格数改成「按 n 自适应 40 / 80」（唯一变量）。

实测两发已经把这条轴的两端都钉住了（同窗口结构、8/8 Pass）：
  v733 = nc80：c4 **655.416** / c5 371.144
  v734 = nc40：c4 714.664      / c5 **317.146**
⇒ c4 要小盒（80 格），c5 要少扫（40 格）。机制：
  每核全点扫描 = ceil(nc/40) 遍，代价 ∝ **n·ceil(nc/40)**；精确 = 每格查询 × 候选 = (m/nc)·(n/nc)，代价 ∝ **mn/nc**。
  ⇒ n 大时扫描项压过盒收益 ⇒ 40 格（每核 1 遍）；n 小时盒收益压过扫描 ⇒ 80 格。
  c5 n≈61440 > 32768 ⇒ 40；c4 n≈20480 ≤ 32768 ⇒ 80。
这是 shape 相关的**自适应规则**（不是认 8 个 shape），阈值来自「n 的判题机分箱：c4 [16384,24576)、c5 [57344,65536)」这两段的中点附近。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v734-qcells-nc40"
DST = r"ops\radius\v735-qcells-ncby-n"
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

old = ("    //   [v734] 格数 80→40：一格整块只由一个核处理（并行度 = 格数），而每处理一格就要**扫一遍全部 n 点**\n"
       "    //   ⇒ 每核的全点扫描遍数 = ceil(nc/40)。80 格 = 40 核各 2 格 = 2 遍；**40 格 = 各 1 格 = 1 遍**。\n"
       "    //   代价：候选 n/nc 翻倍 ⇒ 精确项约翻倍；c4 的 F 已占 87%，对它大约打平。\n"
       "    //   实测曲线：nc=16 ⇒ 24 核闲置（c5 939）| 64 ⇒ 2 遍 | 80 ⇒ 2 遍 | 本包 40 ⇒ 1 遍。\n"
       "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）；40 = 5×4×2（DD=3）/ 8×5×1（DD=2）。\n"
       "    const int nc = 40;\n"
       "    int width[3];\n"
       "    if (DD == 3) { width[0]=5; width[1]=4; width[2]=2; }\n"
       "    else         { width[0]=8; width[1]=5; width[2]=1; }")
new = ("    //   [v735] 格数按 n 自适应（每核全点扫描 = ceil(nc/40) 遍，精确 = 每格查询×候选）：\n"
       "    //   扫描代价 ∝ n·ceil(nc/40)，精确代价 ∝ mn/nc ⇒ n 大时少扫（40 格 = 每核 1 遍），\n"
       "    //   n 小时收窄盒（80 格）。实测（同一窗口结构、8/8 Pass）：\n"
       "    //     nc=40：c4 714.664 / c5 **317.146**        nc=80：c4 **655.416** / c5 371.144\n"
       "    //   ⇒ c5 n≈61440 走 40，c4 n≈20480 走 80。阈值 32768 取自 n 分箱 c4[16384,24576)/c5[57344,65536) 之间。\n"
       "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）：40 = 5×4×2 / 8×5×1；80 = 5×4×4 / 16×5×1。\n"
       "    const int nc = (a.n > 32768) ? 40 : 80;\n"
       "    int width[3];\n"
       "    if (DD == 3) { width[0]=5; width[1]=4; width[2]=(nc==40)?2:4; }\n"
       "    else         { width[0]=(nc==40)?8:16; width[1]=5; width[2]=1; }")
assert txt.count(old) == 1
txt = txt.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v734 = 160639, Δ=%+d)" % (len(raw) - 160639))
assert "const int nc = (a.n > 32768) ? 40 : 80;" in txt
print("锚点自检 OK")
# 宽度乘积自检
for dd, w40, w80 in [(3, (5,4,2), (5,4,4)), (2, (8,5,1), (16,5,1))]:
    p40 = w40[0]*w40[1]*(w40[2] if dd == 3 else 1)
    p80 = w80[0]*w80[1]*(w80[2] if dd == 3 else 1)
    print("  DD=%d  nc40 宽 %s ⇒ %d 格  |  nc80 宽 %s ⇒ %d 格  | 每维≤16: %s"
          % (dd, w40, p40, w80, p80, all(x <= 16 for x in w40 + w80)))
