# -*- coding: utf-8 -*-
"""v870-slim-mech = v867 的机制 + 删掉 ≥4.3 KB 整行注释 ⇒ 净源码 **−2600 B 相对 v848**。

判别「体积税」是按**源码字节**还是按**二进制布局**：
  分支 A（税按源码字节）：µs 四格回到 v848 基线，ms 三格仍 −5.6/−12/−3.1% ⇒ 净赚；
  分支 B（税按布局）：µs 四格仍 +6% ⇒ 与 v867 同读数 ⇒ 以后所有 ms 机制必须从二进制里减。

等价性：① 相对 v867 只删整行 `//` 注释（去注释后逐行比对必须完全一致）；
        ② 相对 v848 的语义差别就是 v867 那一处（8/8 + 29/29 已验）。
"""
import hashlib
import pathlib
import shutil

SRC = pathlib.Path("ops/radius/v867-nopadcheck")
DST = pathlib.Path("ops/radius/v870-slim-mech")
REF = pathlib.Path("ops/radius/v848-clamp-gridpair/op_kernel/radius.cpp")
if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
p = DST / "op_kernel/radius.cpp"
raw = p.read_text(encoding="utf-8")

TARGET = 4400          # 让净字节明显低于 v848（v867 是 +1686 B）
lines = raw.split("\n")
out, kept_cmt, dropped, dropped_bytes = [], 0, 0, 0
for ln in lines:
    s = ln.strip()
    if dropped_bytes < TARGET and s.startswith("//") and "*/" not in s and "/*" not in s:
        dropped += 1
        dropped_bytes += len(ln.encode("utf-8")) + 1
        continue
    out.append(ln)
p.write_text("\n".join(out), encoding="utf-8", newline="\n")

b = p.read_bytes()
ref = len(REF.read_bytes())
print("删整行注释 %d 行 / %d B" % (dropped, dropped_bytes))
print("v848 %d B | 本包 %d B | 净 %+d B" % (ref, len(b), len(b) - ref))
print("CRLF", b.count(b"\r\n"), "md5", hashlib.md5(b).hexdigest().upper())


def nosec(t):
    return "\n".join(ln.rstrip() for ln in t.split("\n")
                     if ln.strip() and not ln.strip().startswith("//"))


print("去注释后与 v867 逐行相同:", nosec(raw) == nosec(b.decode("utf-8")))
