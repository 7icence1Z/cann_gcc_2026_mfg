# -*- coding: utf-8 -*-
"""把 build/v1960_c6cells/_c6l_block.txt 的两段插入 v1960-c6-cells/op_kernel/radius.cpp。

锚点 1（新增函数定义）：`#endif  // RADIUS_HAVE_VEC` + 空行 + `template <int DD, bool FP16, bool SMALL_US = false>`
锚点 2（调用点）：`armWorth` 块收尾 `}` 之后、`// [v368 ...` 之前

只做"插入"，不改任何既有字节；写回 UTF-8 + LF。
"""
import pathlib
import sys

ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
PKG = ROOT / "ops/radius/v1960-c6-cells"
SRC = PKG / "op_kernel/radius.cpp"
PAY = ROOT / "build/v1960_c6cells/_c6l_block.txt"

DEF_ANCHOR = "#endif  // RADIUS_HAVE_VEC\n\ntemplate <int DD, bool FP16, bool SMALL_US = false>"
CALL_ANCHOR = "    // [v368 \u00b7 \u7b2c 158 \u70ae] **\u672c\u53d1\u552f\u4e00\u53d8\u91cf**"

text = SRC.read_text(encoding="utf-8")
raw = PAY.read_bytes()
if b"\r\n" in raw:
    sys.exit("payload has CRLF")
parts = raw.decode("utf-8").split("//#@SPLIT@#//\n")
if len(parts) != 2:
    sys.exit("payload split marker count != 1: %d" % len(parts))
defs, call = parts[0], parts[1]

if DEF_ANCHOR not in text:
    sys.exit("anchor1 not found")
if text.count(DEF_ANCHOR) != 1:
    sys.exit("anchor1 not unique: %d" % text.count(DEF_ANCHOR))
if CALL_ANCHOR not in text:
    sys.exit("anchor2 not found")
if text.count(CALL_ANCHOR) != 1:
    sys.exit("anchor2 not unique: %d" % text.count(CALL_ANCHOR))

before = len(text.split("\n"))
text = text.replace(DEF_ANCHOR, defs + DEF_ANCHOR, 1)
text = text.replace(CALL_ANCHOR, call + CALL_ANCHOR, 1)
after = len(text.split("\n"))

out = text.encode("utf-8")
if b"\r\n" in out:
    sys.exit("result has CRLF")
SRC.write_bytes(out)
print("lines: %d -> %d (+%d)" % (before, after, after - before))
print("bytes: %d" % len(out))
