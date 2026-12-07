# -*- coding: utf-8 -*-
"""seg fixture 第二批：造 `gate322 == false` 的形状（fp32 ∧ D=2 ∧ k<64）⇒ 标量链走 **v313 三区探针**。
v791 的 `probe` 分支只在真机上验证过 `bhead` 分支（j4s2 = k64 ⇒ gate322 true）⇒ 这两条补上 probe 分支。

`j4s2k32`：c4 形状 + seg + k=32（n=20480 ≥ 4096 ⇒ 进 v791 的闸）
`j6s2k32`：c6 形状 + seg + k=32（n=6144）

注意：ref.bin 用的是「批内升序、不重复」的理想列表，而 bhead 分支按题面/真机口径会写重复
⇒ verify 在这类 fixture 上**恒 FAIL**，只能比「mismatch 数与基线是否逐字节相同」+ µs。

用法: python -X utf8 -B build/cloud24_mkfix3.py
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
    ("j4s2k32", "fp32", "0.126", 20480, 28, 32, 2, "0.2", 2),   # c4 形状 + seg + k<64 ⇒ probe 分支
    ("j6s2k32", "fp32", "0.126", 6144, 96, 32, 2, "0.2", 2),    # c6 形状 + seg + k<64
]

rc, out, err = ssh.run("cat > /root/rb/bin/mkfix24c.py <<'EOP'\n" + GEN + "\nEOP\necho up", 120)
print("upload:", rc, out.strip()[:40], flush=True)
if rc != 0:
    print(err[:400]); sys.exit(1)

for name, dt, r, n, m, k, d, fill, nb in CASES:
    cmd = f"cd /root/rb && python3 bin/mkfix24c.py bins/{name} {dt} {r} {n} {m} {k} {d} {fill} {nb}"
    rc, out, err = ssh.run(cmd, 900)
    print(out.strip() or err.strip()[:300], flush=True)
