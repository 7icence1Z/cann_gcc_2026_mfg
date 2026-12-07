# -*- coding: utf-8 -*-
"""探针（**永不发射**）：把 v725 的 nc 强制成 256、并把 n 门放开到 n>=0，
让 29 个常规用例都能走 256 格那条代码路径，用 A/B 逐字节相等来证明
（a）width=16 不会撑爆 `freq[16]`；（b）格数 256 下 bin/cuts/ticket 自洽。

之所以需要这个探针：29 用例最大 m=4097，够不到 `a.m>=16384` 这一档，
否则 c4 那 256 格分支就是"没被测过的代码"拿去赌判题额度。
"""
import io, os, shutil, hashlib

SRC = r"ops\radius\v725-qcells-ngate"
DST = r"ops\radius\v725x-probe256"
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

a = "    const int nc = (a.m >= 16384) ? 256 : 128;"
b = "    const int nc = 256;   // [探针] 强制走 256 格分支"
assert txt.count(a) == 1
txt = txt.replace(a, b)

a2 = "    if (a.bx == 1 && a.by == 1 && a.n >= 12288 &&"
b2 = "    if (a.bx == 1 && a.by == 1 &&"
assert txt.count(a2) == 1
txt = txt.replace(a2, b2)

io.open(p, "w", encoding="utf-8", newline="").write(txt)
raw = io.open(p, "rb").read()
assert b"\r\n" not in raw
print("探针 md5 =", hashlib.md5(raw).hexdigest().upper(), " 字节 =", len(raw))
