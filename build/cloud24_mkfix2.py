# -*- coding: utf-8 -*-
"""多批（seg）fixture：验「判题机 c4/c5 是否落在 `seg` 标量回退路径」。

动机：单批、判题形状（m=28, n=20480, D=2, fp32, 20% 填满）在真机上只读 **24 µs**，
而判题机 c4 读 **628 µs**（26×）。`driver2` 走真 `aclnnRadius` ⇒ host tiling 参与 ⇒ 派发一致。
所以在同一形状上能造成 26× 差异的只剩 `bx>1 ⇒ a.seg ⇒ RadiusScanQuery`（逐查询**标量**链）：
  `n=10240 × ~40 cycle ≈ 410k cycle ≈ 235 µs/查询`，每核 1 条查询 ⇒ 与 628 µs 同量级。

用法: python -X utf8 -B build/cloud24_mkfix2.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path("build").resolve()))
import cloud24_ssh as ssh  # noqa: E402

GEN = r'''
import sys, math
from pathlib import Path
import numpy as np
d, dtype, rs, nx, m, k, D, fill, nb = sys.argv[1:10]
nx, m, k, D, nb = int(nx), int(m), int(k), int(D), int(nb)
r = np.float32(float(rs)); fill = float(fill)
t = np.float16 if dtype == "fp16" else np.float32
# 总点数 nx 均分到 nb 批；每批在自己的立方体内铺满，保证批内密度 ≈ fill
per = nx // nb
if D == 2:
    S = math.sqrt(math.pi * float(r) ** 2 * per / (fill * k))
else:
    S = (4.0 / 3.0 * math.pi * float(r) ** 3 * per / (fill * k)) ** (1.0 / 3.0)
rng = np.random.RandomState(2026)
MP = max(1, m // nb)
x = np.zeros((per * nb, D), t); y = np.zeros((MP * nb, D), t)
px = [0]; py = [0]
for b in range(nb):
    x[b * per:(b + 1) * per] = (rng.rand(per, D) * S).astype(t)
    y[b * MP:(b + 1) * MP] = (rng.rand(MP, D) * S).astype(t)
    px.append((b + 1) * per); py.append((b + 1) * MP)
xf = x.astype("f4"); yf = y.astype("f4")
r2 = np.float32(r) * np.float32(r)
ref = np.full((2, MP * nb, k), -1, np.int64)
for b in range(nb):
    for i in range(py[b], py[b + 1]):
        v = ((xf[px[b]:px[b + 1]] - yf[i]) ** 2).sum(1)
        ids = np.flatnonzero(v <= r2)[:k] + px[b]
        ref[0, i, :len(ids)] = i
        ref[1, i, :len(ids)] = ids
p = Path(d); p.mkdir(parents=True, exist_ok=True)
x.tofile(p / "x.bin"); y.tofile(p / "y.bin"); ref.tofile(p / "ref.bin")
np.array(px, "i8").tofile(p / "ptrx.bin"); np.array(py, "i8").tofile(p / "ptry.bin")
(p / "r.txt").write_text(rs + "\n")
print(d, "nb=%d m=%d fill=%.3f" % (nb, MP * nb, np.count_nonzero(ref[1] >= 0) / float(MP * nb * k)))
'''

CASES = [
    ("j4s2", "fp32", "0.126", 20480, 28, 64, 2, "0.2", 2),   # c4 形状 + seg
    ("j4s8", "fp32", "0.126", 20480, 32, 64, 2, "0.2", 8),   # 批更多
    ("j5s2", "fp16", "0.126", 61440, 28, 64, 3, "0.2", 2),   # c5 形状 + seg
]

rc, out, err = ssh.run("cat > /root/rb/bin/mkfix24b.py <<'EOP'\n" + GEN + "\nEOP\necho up", 120)
print("upload:", rc, out.strip()[:40], flush=True)
if rc != 0:
    print(err[:400]); sys.exit(1)

for name, dt, r, n, m, k, d, fill, nb in CASES:
    cmd = f"cd /root/rb && python3 bin/mkfix24b.py bins/{name} {dt} {r} {n} {m} {k} {d} {fill} {nb}"
    rc, out, err = ssh.run(cmd, 900)
    print(out.strip() or err.strip()[:300], flush=True)
