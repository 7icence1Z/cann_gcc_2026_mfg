import io
p = r"ops/radius/v1430-c6gate/op_kernel/radius.cpp"
src = io.open(p, encoding="utf-8", newline="").read()
lines = src.split("\n")
assert lines[1299].startswith("            const bool rowOK = bs && sk.burst && (!a.seg) && (!a.ignSame) && (!segGate)"), lines[1299]
assert lines[1300].strip() == "&& (a.k > 0) && (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u);", lines[1300]
lines[1299] = ("            const bool rowOK = bs && sk.burst && (!a.seg) && (!a.ignSame)"
               "   // [v1430] 唯一变量：删掉 && (!segGate)")
# 上一条注释：原文的六条判据说明要跟着改一个字（否则注释与代码不符）
assert lines[1295].strip().startswith("//   \u5224\u636e\uff08\u516d\u6761"), lines[1295]
lines[1295] = lines[1295].replace("\u516d\u6761", "\u4e94\u6761")
out = "\n".join(lines)
assert out.count("\r\n") == 0
io.open(p, "w", encoding="utf-8", newline="\n").write(out)
b = io.open(p, "rb").read()
print("bytes", len(b), "lines", b.count(b"\n"), "CRLF", b.count(b"\r\n"))
print("segGate occurrences:", out.count("segGate"))
import re
for m in re.finditer("segGate", out):
    ln = out[:m.start()].count("\n") + 1
    print("  L%d"%ln, lines[ln-1][:110])
