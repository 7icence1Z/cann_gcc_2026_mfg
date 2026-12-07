# -*- coding: utf-8 -*-
import io, re
p = r"ops\radius\v2335-us4-fma\op_kernel\radius.cpp"
L = io.open(p, encoding="utf-8", newline="").read().split("\n")
pat = re.compile(r'\bAdds\s*\(')
hits = [(i, s.strip()) for i, s in enumerate(L, 1) if pat.search(s) and not s.strip().startswith("//")]
print("kernel 里 Adds( 调用点 %d 个（不含注释行）\n" % len(hits))
for i, s in hits:
    print("%5d | %s" % (i, s[:165]))
