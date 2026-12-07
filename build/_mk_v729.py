# -*- coding: utf-8 -*-
"""建 v729-qcells-nc32 = v728 之上把空间格数 64 → 32（仅在判据 1 命中时才跑）。

判据 1（见 ops/radius/v728-qcells-nc64/NOTES.md）：v728 的 **c5 < 495 µs** ⇒ 格数方向确认 ⇒ 再降一档。
本包唯一变量：`const int nc = 64;` → `const int nc = 32;`，width 表按 2 重分配
（DD=3 `{8,4,1}`、DD=2 `{8,4,1}`，乘积 32，每维 ≤ 16）。判据常数仍保持 128（路由不变、单一变量）。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v728-qcells-nc64"
DST = r"ops\radius\v729-qcells-nc32"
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

old = ("    //   [v728] 格数 128→64：v725 抬到 256 格时 c4 +22%（`6b048ac0…`）⇒ 旋钮梯度指向更少。\n"
       "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）。\n"
       "    const int nc = 64;\n"
       "    int width[3];\n"
       "    if (DD == 3) { width[0]=4; width[1]=4; width[2]=4; }\n"
       "    else         { width[0]=8; width[1]=8; width[2]=1; }")
new = ("    //   [v729] 格数 64→32：v728 的 c5 读数确认方向（见其 NOTES 判据 1）。\n"
       "    //   每维 width 必须 ≤ 16（下面 `freq[16]` 用 b ≤ width−1）。\n"
       "    const int nc = 32;\n"
       "    int width[3];\n"
       "    if (DD == 3) { width[0]=8; width[1]=4; width[2]=1; }\n"
       "    else         { width[0]=8; width[1]=4; width[2]=1; }")
assert txt.count(old) == 1, "锚点命中 %d 次" % txt.count(old)
txt = txt.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("md5  =", hashlib.md5(raw).hexdigest().upper())
print("字节 =", len(raw), "(v728 = 159801, Δ=%+d)" % (len(raw) - 159801))
assert "const int nc = 32;" in txt and "const int nc = 64;" not in txt
print("锚点自检 OK")
