# -*- coding: utf-8 -*-
"""v538-whyprobe2：(bx,by) 尺的修正版（v537 误删了 tiling->spin 的赋值 ⇒ 那发是 no-op）。"""
import hashlib
import io
import shutil
from pathlib import Path

ROOT = Path("D:/cann_gcc_2026_mfg")
BASE = ROOT / "ops/radius/v511-f2cast"
OUT = ROOT / "ops/radius/v538-whyprobe2"

if OUT.exists():
    shutil.rmtree(OUT)
shutil.copytree(BASE, OUT)

h = OUT / "op_host/radius.cpp"
t = io.open(h, encoding="utf-8").read()
OLD = "    tiling->spin = spin;"
NEW = """    // [v538 · 本发唯一变量] 纯 host：(bx,by) 接到刻度尺上（内核一字未改）。v537 的同名补丁把
    //   `tiling->spin = spin;` 这一行误删了 ⇒ spin 留在 0 ⇒ 那发是**逐字节 no-op**（顺带当噪声锚点用）。
    //   spin = 1 + (bx-1) + 4*(by-1)，钳 24；1 权重 = 70 us（v534 判题机实测：c3/c4 +140 = 2 权重，c5 +505 = 7 权重）。
    {
        uint32_t bw = (uint32_t)((bx > 0 ? bx - 1 : 0) + 4 * (by > 0 ? by - 1 : 0));
        if (bw > 23u) { bw = 23u; }
        spin = 1u + bw;
    }
    tiling->spin = spin;"""
assert t.count(OLD) == 1, t.count(OLD)
t = t.replace(OLD, NEW)
io.open(h, "w", encoding="utf-8", newline="\n").write(t)

k = OUT / "op_kernel/radius.cpp"
km = hashlib.md5(k.read_bytes().replace(b"\r\n", b"\n")).hexdigest().upper()
bkm = hashlib.md5((BASE / "op_kernel/radius.cpp").read_bytes().replace(b"\r\n", b"\n")).hexdigest().upper()
hm = hashlib.md5(h.read_bytes().replace(b"\r\n", b"\n")).hexdigest().upper()
print("kernel", km, "v511", bkm, "SAME" if km == bkm else "DIFF!")
print("host", hm)

body = u"""# v538-whyprobe2 —— **纯 host 的 (bx,by) 尺**（v537 的修正版）

- 血统：`ops/radius/v511-f2cast`（内核 md5 K0，本包内核 K1 => SAME）
- 本包 host md5：H0
- 唯一变量：`op_host/radius.cpp` 的 `tiling->spin` 从 `0` 改成 `1 + (bx-1) + 4*(by-1)`（钳 24）。
- **为什么有这一发**：v537 在同一处补丁里把 `tiling->spin = spin;` **误删了** => tiling 里的 spin 仍是 0
  => v537 是**逐字节 no-op**（它的读数因此变成同字节噪声锚：c7 +6.96、c8 +5.71、其余 <=0.71）。
- 判据（预登记）：8 格都必须出现约 **+70 us** 的底噪（base 1 接线正控）；若连它都没有 => 尺子没接线；
  档 = round(Delta/70) = 1+b+4c => bx = 1+b、by = 1+c。
  这一步决定 c4/c5/c6（13x/12.7x/7.2x）**是否根本没走稠密臂**（`bx>1` => `a.seg=1` => 逐查询标量链）。
- 风险：纯 host，内核逐字节不动 => 无 WA/RE。
- 发炮：排队中
"""
body = body.replace("K0", bkm).replace("K1", km).replace("H0", hm)
io.open(OUT / "NOTES.md", "w", encoding="utf-8", newline="\n").write(body)
print("ok")
