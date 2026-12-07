# -*- coding: utf-8 -*-
"""按**判题真实形状**造真机 fixture（单批，first-K 语义，精确 r）。

为什么必须造：`driver2` 的参考答案绑在 bench 目录里（`x.bin/y.bin/ref.bin`），
命令行传的 m/k/n 只影响 kernel 侧，不改变 ref ⇒ 形状不匹配就是 `verify=FAIL`。
而今天之前所有 A/B 用的都是 `m=6000` 的 fixture，判题机 c4/c5 实测 **m≈28**（v619 尺子）⇒ 全部读数是错形状下的。

用法: python -X utf8 -B build/cloud24_mkfix.py
生成 4 个 bench（判题形状 + 命中率 20%）：
  js4_c4  m=28 k=64 n=20480 D=2 fp32   （c4：D=2, !fp16, K>=64, n∈[16384,24576)）
  js4_c5  m=28 k=64 n=61440 D=3 fp16   （c5：D=3, fp16, K>=64, n∈[57344,65536)）
  js4_c6  m=60 k=32 n=6144  D=2 fp32   （c6：K<64, n<8192）
  js4_c3  m=100 k=64 n=16384 D=2 fp16  （c3：fp16, K>=64, n 未知，取 c3 档）
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path("build").resolve()))
import cloud24_ssh as ssh  # noqa: E402

GEN = r'''
import sys, math
from pathlib import Path
import numpy as np
d, dtype, rs, n, m, k, D, fill = sys.argv[1:9]
n, m, k, D = int(n), int(m), int(k), int(D)
r = np.float32(float(rs)); fill = float(fill)
t = np.float16 if dtype == "fp16" else np.float32
if D == 2:
    S = math.sqrt(math.pi * float(r) ** 2 * n / (fill * k))
else:
    S = (4.0 / 3.0 * math.pi * float(r) ** 3 * n / (fill * k)) ** (1.0 / 3.0)
rng = np.random.RandomState(2026)
x = (rng.rand(n, D) * S).astype(t)
y = (rng.rand(m, D) * S).astype(t)
xf = x.astype("f4"); yf = y.astype("f4")
r2 = np.float32(r) * np.float32(r)
ref = np.full((2, m, k), -1, np.int64)
for i in range(m):
    v = ((xf - yf[i]) ** 2).sum(1)
    ids = np.flatnonzero(v <= r2)[:k]
    ref[0, i, :len(ids)] = i
    ref[1, i, :len(ids)] = ids
p = Path(d); p.mkdir(parents=True, exist_ok=True)
x.tofile(p / "x.bin"); y.tofile(p / "y.bin"); ref.tofile(p / "ref.bin")
np.array([0, n], "i8").tofile(p / "ptrx.bin"); np.array([0, m], "i8").tofile(p / "ptry.bin")
(p / "r.txt").write_text(rs + "\n")
print(d, "fill=%.3f" % (np.count_nonzero(ref[1] >= 0) / float(m * k)), "S=%.3f" % S)
'''

CASES = [
    ("js4_c4", "fp32", "0.126", 20480, 28, 64, 2),
    ("js4_c5", "fp16", "0.126", 61440, 28, 64, 3),
    ("js4_c6", "fp32", "0.126", 6144, 60, 32, 2),
    ("js4_c3", "fp16", "0.126", 16384, 100, 64, 2),
]

rc, out, err = ssh.run("cat > /root/rb/bin/mkfix24.py <<'EOP'\n" + GEN + "\nEOP\necho up", 120)
print("upload:", rc, out.strip()[:40], flush=True)
if rc != 0:
    print(err[:400]); sys.exit(1)

for name, dt, r, n, m, k, d in CASES:
    cmd = f"cd /root/rb && python3 bin/mkfix24.py /root/rb/bins/{name} {dt} {r} {n} {m} {k} {d} 0.2"
    rc, out, err = ssh.run(cmd, 900)
    print(out.strip() or err.strip()[:300], flush=True)
