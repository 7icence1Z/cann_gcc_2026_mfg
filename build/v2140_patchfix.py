# -*- coding: utf-8 -*-
"""把 build/v2140_patch.py 的尾部（E11..E15 段）重写成正确形式。

上一版用 `edit` 改坏了：`out = src` 被吃掉、多出一行残缺的 `REPL.append`。
这里按 marker 截断后整段重写，仍保持 LF。
"""
import io
from pathlib import Path

P = Path("build/v2140_patch.py")
t = P.read_text(encoding="utf-8", newline="")
MARK = "# ---------------- E11..E15"
i = t.find(MARK)
assert i > 0, "marker not found"
head = t[:i]

TAIL = '''# ---------------- E11..E15 对平面的 **float 视图索引修正**（记录步长 8 B = 2 个 float 元素）
#   `gSXY` 是 `GlobalTensor<float>`（元素步长 4 B），而对平面按 8 B 记录排
#   => 第 k 条记录起始于**元素号 2k**。漏乘 2 会让 DMA 从半程偏移起读（v2140 第一版就是这个错，
#   被 `build/v2140_verify.py --only 2` 的 `B == P` 逐字节对拍当场抓住，43 例里 23 例报错）。
for _old, _exp in (
    ("DataCopyPad(u.raw, gSXY[(uint32_t)(cstart + o)],", 1),
    ("DataCopyPad(u.raw, gSZJ[(uint32_t)(cstart + o)],", 1),
    ("DataCopyPad(u.raw, gQXY[(uint32_t)qbase],", 2),
    ("DataCopyPad(u.raw[256], gQZJ[(uint32_t)qbase],", 2),
    ("DataCopyPad(u.raw, gQZJ[(uint32_t)qbase],", 1),
):
    _new = _old.replace("(uint32_t)(cstart + o)", "(uint32_t)(2 * (cstart + o))")
    _new = _new.replace("(uint32_t)qbase", "(uint32_t)(2 * qbase)")
    REPL.append((_old, _new, "E11+%d" % _exp, _exp))

out = src
for item in REPL:
    old, new, tag = item[0], item[1], item[2]
    exp = item[3] if len(item) > 3 else 1
    n = out.count(old)
    if n != exp:
        print("FAIL %s: hits=%d (expect %d)" % (tag, n, exp))
        sys.exit(1)
    out = out.replace(old, new, exp)
    print("ok   %s  x%d (+%d B)" % (tag, exp, len(new) - len(old)))

P.write_text(out, encoding="utf-8", newline="\\n")
print("wrote %s  bytes %d -> %d" % (P, len(src.encode("utf-8")), len(out.encode("utf-8"))))
'''

new = head + TAIL
assert "\r" not in new
io.open(P, "w", encoding="utf-8", newline="\n").write(new)
print("patch script rewritten: %d -> %d B" % (len(t.encode()), len(new.encode())))
import py_compile
py_compile.compile(str(P), doraise=True)
print("py_compile OK")
