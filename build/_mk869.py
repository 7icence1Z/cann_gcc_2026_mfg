# -*- coding: utf-8 -*-
"""v869-slim4k = v848 **纯删除**注释（≥4 KB），判别「体积税」是按源码字节还是按二进制布局算的。

为什么值得一炮：v867 的 ms 机制真赢（c4 −5.6% / c5 −12.0% / c6 −3.1%，同二进制漂移仅 ±1.5%），
但 +1686 B 源码换来 µs 四格 +6%（c1/c7，漂移 +0.1%）⇒ 净 −0.81 分。
若税是**源码字节**驱动，则删注释就能把税退回，ms 机制立即变成净赚；
若删了 4 KB 注释 µs 四格一点不动，则税是**二进制布局/内联**驱动 ⇒ 必须从二进制里减，方向完全不同。

语义等价性：只删整行 `//` 注释，C++ 语义不可能改变（`/* */` 一律不动，行尾注释不动）。
"""
import hashlib
import pathlib
import shutil

SRC = pathlib.Path("ops/radius/v848-clamp-gridpair")
DST = pathlib.Path("ops/radius/v869-slim4k")
if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = DST / "op_kernel/radius.cpp"
raw = p.read_text(encoding="utf-8")
lines = raw.split("\n")
TARGET = 4200          # 目标：删 ≥ 4200 B 的整行注释
out, dropped, dropped_bytes = [], [], 0
for ln in lines:
    s = ln.strip()
    # 只删「整行注释」：以 // 开头（含 4 空格缩进），且不是 /** */ 块
    if dropped_bytes < TARGET and s.startswith("//") and "*/" not in s and "/*" not in s:
        dropped.append(ln)
        dropped_bytes += len(ln.encode("utf-8")) + 1
        continue
    out.append(ln)
p.write_text("\n".join(out), encoding="utf-8", newline="\n")

b = p.read_bytes()
print("删掉整行注释 %d 行 / %d B" % (len(dropped), dropped_bytes))
print("源码 %d B -> %d B（净 %+d B，相对 v848）" % (len(raw.encode("utf-8")), len(b), len(b) - len(raw.encode("utf-8"))))
print("CRLF", b.count(b"\r\n"), "md5", hashlib.md5(b).hexdigest().upper())

# 语义自检：把两份源码的注释再去掉一次后比较（保证除了注释没有任何差别）
def nosec(t):
    res = []
    for ln in t.split("\n"):
        s = ln.strip()
        if s.startswith("//"):
            continue
        res.append(ln.rstrip())       # 行尾空白无关
    while res and not res[-1].strip():
        res.pop()
    return "\n".join(x for x in res if x.strip() != "")
a, c = nosec(raw), nosec(b.decode("utf-8"))
print("去注释后逐行相同:", a == c, "| 行数", len(a.split(chr(10))), len(c.split(chr(10))))
