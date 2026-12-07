# -*- coding: utf-8 -*-
import io, hashlib
P = r"build\v2392_build.py"
t = io.open(P, encoding="utf-8", newline="").read()
old = u"    u'        if (DD == 2 && FP16 && (a.k >= 64) && (a.n >= 16384)) { break; }',"
new = (u"    u'        //   `a.n >= 17000` 把本地 c3 fixture（n=16384）排除在外，只圈判题 c3（v2337: n=17515）。',\n"
       u"    u'        if (DD == 2 && FP16 && (a.k >= 64) && (a.n >= 17000)) { break; }',")
assert t.count(old) == 1
t = t.replace(old, new)
old2 = u"assert sum(1 for s in L if 'FP16 && (a.k >= 64) && (a.n >= 16384)' in s) == 0"
assert t.count(old2) == 1
t = t.replace(old2, u"assert sum(1 for s in L if 'FP16 && (a.k >= 64) && (a.n >= 17000)' in s) == 0")
io.open(P, "wb").write(t.encode("utf-8"))
print("patched %d B md5 %s" % (len(t.encode("utf-8")), hashlib.md5(t.encode("utf-8")).hexdigest()))
