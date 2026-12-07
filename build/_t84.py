# -*- coding: utf-8 -*-
import io
p = r"build\v2393_build.py"
t = io.open(p, encoding="utf-8", newline="").read()
old = """ANCHOR_DECL = 4535 - 1
assert 'cidCache' in L[ANCHOR_DECL], repr(L[ANCHOR_DECL][:120])"""
new = """ANCHOR_DECL = 4246 - 1
assert 'nq > (int64_t)RadiusCsrUB<DD>::pcap' in L[ANCHOR_DECL], repr(L[ANCHOR_DECL][:120])"""
assert t.count(old) == 1
t = t.replace(old, new)
b = t.encode("utf-8")
io.open(p, "wb").write(b)
print("patched %d B" % len(b))
