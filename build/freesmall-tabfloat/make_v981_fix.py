# -*- coding: utf-8 -*-
"""v981-tabfloatfix = v980-tabc2vec + 修 AICore「unsigned↔浮点强转」编译错误。

判题机原文（sid 6b0677a785ad43bbe0e43891, result[0].msg）：
    radius.cpp:1096:68: error: cast between floating and unsigned integer variable
                        is not allowed in aicore function
            for (uint32_t e = 0; e < len; ++e) { ft.SetValue(e, (float)(e * st)); }
    radius.cpp:1101:34: error: cast between floating and unsigned integer variable
                        is not allowed in aicore function
                Adds(ftd, ft, (float)(st * len), (int32_t)cnt);

唯一改动 = 两条 `(float)(<uint32 表达式>)` 加一层 `(int32_t)`：
    L1096  (float)(e * st)      -> (float)(int32_t)(e * st)
    L1101  (float)(st * len)    -> (float)(int32_t)(st * len)
量值域：e*st <= 2047*12 = 24564 ；st*len <= 12*1024 = 12288 ⇒ int32 无溢出 ⇒ 数值逐位不变。
"""
import hashlib
import shutil
import sys
from pathlib import Path

SRC_PKG = Path("ops/radius/v980-tabc2vec")
DST_PKG = Path("ops/radius/v981-tabfloatfix")

SRC_MD5 = "E44CC4BF8D62307EFAB8E4CE7CE0A4BF"
SRC_BYTES = 134193

if DST_PKG.exists():
    sys.exit("REFUSE: %s 已存在（不许覆盖）" % DST_PKG)

src = SRC_PKG / "op_kernel/radius.cpp"
raw = src.read_bytes()
if hashlib.md5(raw).hexdigest().upper() != SRC_MD5:
    sys.exit("REFUSE: 起点 md5 %s != %s" % (hashlib.md5(raw).hexdigest().upper(), SRC_MD5))
if len(raw) != SRC_BYTES:
    sys.exit("REFUSE: 起点字节 %d != %d" % (len(raw), SRC_BYTES))
text = raw.decode("utf-8")
if "\r\n" in text:
    sys.exit("REFUSE: 起点含 CRLF")

PAIRS = [
    ("ft.SetValue(e, (float)(e * st));",
     "ft.SetValue(e, (float)(int32_t)(e * st));"),
    ("Adds(ftd, ft, (float)(st * len), (int32_t)cnt);",
     "Adds(ftd, ft, (float)(int32_t)(st * len), (int32_t)cnt);"),
]

shutil.copytree(SRC_PKG, DST_PKG)
out = text
for old, new in PAIRS:
    n = out.count(old)
    if n != 1:
        shutil.rmtree(DST_PKG)
        sys.exit("REFUSE: 锚点 %r 命中 %d 次（期望 1）" % (old, n))
    out = out.replace(old, new)

# 复核：新块里不许再有任何 (float)(<非 int32 先转>) 形态的 unsigned 强转
lines = out.split("\n")
for i, L in enumerate(lines, 1):
    s = L.strip()
    if "(float)(" in s and "int32_t" not in s:
        print("  [WARN] L%d 仍有未加 int32_t 的 (float)(...) : %s" % (i, s))

dst = DST_PKG / "op_kernel/radius.cpp"
dst.write_bytes(out.encode("utf-8"))
new = dst.read_bytes()
if b"\r\n" in new:
    sys.exit("REFUSE: 产物含 CRLF")

print("v980 : %6d B  md5 %s" % (SRC_BYTES, SRC_MD5))
print("v981 : %6d B  md5 %s" % (len(new), hashlib.md5(new).hexdigest().upper()))
print("delta vs v980 : %+d B   (期望 +22)" % (len(new) - SRC_BYTES))
print("CRLF = %d   compile-cliff headroom = %d B" % (new.count(b"\r\n"), 390 * 1024 - len(new)))
