# -*- coding: utf-8 -*-
# 体检 + 追加 SELF-CHECK 块。只碰 build/c5seg/。
import hashlib, io, os

p = os.path.join("build", "c5seg", "REPORT.md")
raw = open(p, "rb").read()
txt = raw.decode("utf-8")
prefix = txt
assert "\n---\n\n## SELF-CHECK" not in prefix, "already appended"
pb = prefix.encode("utf-8")
md5 = hashlib.md5(pb).hexdigest().upper()
nbytes = len(pb)
nlines = prefix.count("\n") + (0 if prefix.endswith("\n") else 1)
crlf = txt.count("\r\n")
barecr = txt.count("\r") - crlf
ctrl = [c for c in txt if ord(c) < 0x20 and c not in "\n\t"]
ufffd = txt.count("\ufffd")
bom = raw.startswith(b"\xef\xbb\xbf")
print("preblock: bytes=%d lines=%d crlf=%d barecr=%d ctrl=%d ufffd=%d bom=%s md5=%s"
      % (nbytes, nlines, crlf, barecr, len(ctrl), ufffd, bom, md5))

block = (
    "\n---\n\n"
    "## SELF-CHECK\n\n"
    "以下数值取自**本块之前**的全文（`---` 分隔线之前），md5 同口径，可逐字节复核。\n\n"
    "| 项 | 值 |\n|---|---|\n"
    "| bytes | **%d** |\n"
    "| lines（LF 数） | **%d** |\n"
    "| `\\r\\n` | **%d** |\n"
    "| 裸 `\\r` | **%d** |\n"
    "| 控制字符（除 `\\n`/`\\t`） | **%d** |\n"
    "| `\\ufffd` | **%d** |\n"
    "| BOM | **无** |\n"
    "| md5 | `%s` |\n"
    "| 编码 | UTF-8（无 BOM） |\n"
) % (nbytes, nlines, crlf, barecr, len(ctrl), ufffd, md5)

with io.open(p, "a", encoding="utf-8", newline="") as f:
    f.write(block)

raw2 = open(p, "rb").read()
t2 = raw2.decode("utf-8")
i = t2.index("\n---\n\n## SELF-CHECK")
pre2 = t2[:i + 1].encode("utf-8")
print("verify: truncated-prefix md5 %s (match=%s)"
      % (hashlib.md5(pre2).hexdigest().upper(), hashlib.md5(pre2).hexdigest().upper() == md5))
print("final: bytes=%d lines=%d crlf=%d ctrl=%d ufffd=%d"
      % (len(raw2), t2.count("\n"), t2.count("\r\n"),
         len([c for c in t2 if ord(c) < 0x20 and c not in "\n\t"]), t2.count("\ufffd")))
