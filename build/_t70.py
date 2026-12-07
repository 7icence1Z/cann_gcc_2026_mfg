# -*- coding: utf-8 -*-
import io, re
t = io.open(r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp", encoding="utf-8", newline="").read()
for m in re.finditer(r'a\.bn', t):
    ln = t[:m.start()].count("\n") + 1
    line = t.split("\n")[ln-1].strip()
    print("%5d | %s" % (ln, line[:150]))
print("---- 声明处 ----")
for m in re.finditer(r'bn\s*;', t):
    ln = t[:m.start()].count("\n") + 1
    print("%5d | %s" % (ln, t.split("\n")[ln-1].strip()[:150]))
