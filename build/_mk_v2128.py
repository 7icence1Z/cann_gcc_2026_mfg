# -*- coding: utf-8 -*-
"""build/_mk_v2128.py —— 生成 v2128-t33-c2segrot-csr2（一次性，可复算）。

v2128 = v2123-us4-c2segrot 的 4 个源文件逐字节复制
        + v2126-csr-l1l2l5 的**恰好 2 行代码**（全在 RadiusGlobalCSR 内）：
          L1b  `as = ceil256(al)` → `ceil64(al)`
          L5a  删 `syncAll(); // #1b`
全程二进制读写（LF-only，CRLF=0），不做任何文本解码/换行转换。
"""
import hashlib
import os
import shutil
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.join(ROOT, "ops", "radius", "v2123-us4-c2segrot")
PKG = os.path.join(ROOT, "ops", "radius", "v2128-t33-c2segrot-csr2")
SRC26 = os.path.join(ROOT, "ops", "radius", "v2126-csr-l1l2l5", "op_kernel", "radius.cpp")

FILES = [
    "op_host/radius.cpp",
    "op_kernel/radius.cpp",
    "op_kernel/radius_tiling.h",
    "op_kernel/tiling_key_radius.h",
]


def md5b(b):
    return hashlib.md5(b).hexdigest().upper()


if not os.path.isdir(PKG):
    os.makedirs(os.path.join(PKG, "op_host"))
    os.makedirs(os.path.join(PKG, "op_kernel"))
    print("created", PKG)

for rel in FILES:
    src = os.path.join(BASE, rel)
    dst = os.path.join(PKG, rel)
    shutil.copyfile(src, dst)          # 字节级复制，不经过文本层
    print("copied %-32s %8d B" % (rel, os.path.getsize(dst)))

# ---------------- 改动 1：删 `syncAll(); // #1b`（L4230） ----------------
p = os.path.join(PKG, "op_kernel", "radius.cpp")
b = open(p, "rb").read()
old1 = (b"    PipeBarrier<PIPE_ALL>();\n"
        b"    syncAll();                                    // #1b\n"
        b"    if (bad) { return false; }")
new1 = (b"    PipeBarrier<PIPE_ALL>();\n"
        b"    if (bad) { return false; }")
n1 = b.count(old1)
if n1 != 1:
    raise SystemExit("FAIL 改动1 锚点命中 %d 次（期望 1）" % n1)
b = b.replace(old1, new1, 1)

# ---------------- 改动 2：`as = ceil256(al)` → `ceil64(al)` ----------------
old2 = b"                const int32_t as = (int32_t)((al + 255u) & ~255u);"
new2 = b"                const int32_t as = (int32_t)((al + 63u) & ~63u);"
n2 = b.count(old2)
if n2 != 1:
    raise SystemExit("FAIL 改动2 锚点命中 %d 次（期望 1）" % n2)
b = b.replace(old2, new2, 1)

if b.count(b"\r\n") != 0:
    raise SystemExit("FAIL 生成物含 CRLF")
if b.count(b"\r") != 0:
    raise SystemExit("FAIL 生成物含裸 CR")
open(p, "wb").write(b)

# ---------------- 自检：与 v2126 的两行逐字节一致 ----------------
k26 = open(SRC26, "rb").read()
if new2 not in k26:
    raise SystemExit("FAIL 新 as 行与 v2126 不逐字节一致")
if b" // #1b" in b:
    raise SystemExit("FAIL 仍有 `#1b` 残留")
if b.count(b"syncAll();") != k26.count(b"syncAll();"):
    raise SystemExit("FAIL syncAll() 计数与 v2126 不一致：%d vs %d"
                     % (b.count(b"syncAll();"), k26.count(b"syncAll();")))
if b.count(b"syncAll();") != 7:
    raise SystemExit("FAIL syncAll() 期望 7，实际 %d" % b.count(b"syncAll();"))

print("")
print("=== 生成后 md5 ===")
tot = 0
for rel in FILES:
    q = os.path.join(PKG, rel)
    d = open(q, "rb").read()
    tot += len(d)
    print("  %-32s %8d B  %s  CRLF=%d" % (rel, len(d), md5b(d), d.count(b"\r\n")))
print("  合计 %d B（< 390000）" % tot)
