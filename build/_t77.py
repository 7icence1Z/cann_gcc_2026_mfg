# -*- coding: utf-8 -*-
import io
t = io.open(r"build\_t76.py", encoding="utf-8", newline="").read()
t = t.replace("        ok, cnt = RS.cmp_gold(raw, c[1])\n        print('%-18s %-14s ok=%s  hits=%s  err=%s' % (pkg, nm, ok, cnt, (err or '')[:60]))",
              "        res = RS.cmp_gold(raw, c[1])\n        print('%-18s %-14s cmp=%r' % (pkg, nm, res))")
io.open(r"build\_t76.py", "wb").write(t.encode("utf-8"))
print("ok")
