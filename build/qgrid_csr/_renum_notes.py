# -*- coding: utf-8 -*-
"""NOTES 行号整体 +6（在第 1927 行前插入了 6 行）+ 更新本包内核 md5/体积 + S5 里 probe 措辞。"""
import io
import re

p = "ops/radius/v576-qgrid-csr/NOTES.md"
s = io.open(p, encoding="utf-8", newline="").read()


def f(m):
    n = int(m.group(1))
    return "L%d" % (n + 6 if n >= 1927 else n)


cnt = len(re.findall(r"L(\d{3,4})", s))
s = re.sub(r"L(\d{3,4})", f, s)
s = s.replace("BC49C08F3B8395E666570BF3CCBA0E6E**，162 418 B",
              "5F66E910024CE81DFB64B9621DA9DCA3**，163 174 B")
s = s.replace("`probe/bhead`", "`bhead`（`a.probe` 已从闸里移除，见 §5 第 3 条）")
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("cites=%d  md5ok=%s  probefix=%s" % (cnt, "5F66E910" in s, "已从闸里移除" in s))
