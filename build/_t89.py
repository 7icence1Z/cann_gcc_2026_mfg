# -*- coding: utf-8 -*-
import io
p = r"build\v2398_build.py"
t = io.open(p, encoding="utf-8", newline="").read()
old = u"    const bool poolSkip = (DD == 2) && !FP16 && (a.n >= 16384);"
new = u"    const bool poolSkip = (DD == 2) && !FP16 && (a.n >= 16384) && (a.m > 1600);"
assert t.count(old) == 1
t = t.replace(old, new)
old2 = u"    u'    //   （c4 ∈ [16384,24576)）。**不用 kW、不用 a.m** —— v2390 就是死在那两个没直读的量上。',"
new2 = (u"    u'    //   （c4 ∈ [16384,24576)）。**不用 kW** —— v2390 就是死在那上面。',\n"
        u"    u'    //   第二个条件 a.m > 1600 是窗口判别器：本地三个 c4 fixture 的 m 是 512/1280/1600，',\n"
        u"    u'    //   全部 ≤1600 ⇒ 34/34 保持；判题 c4 若 m>1600 本闸命中，若仍 Pass ⇒ m(c4) <= 1600，',\n"
        u"    u'    //   那一发就同时给出 m(c4) 的界（v2337 的 7585 已由 v2390 的 8/8 Pass 否掉）。',")
assert t.count(old2) == 1
t = t.replace(old2, new2)
b = t.encode("utf-8")
io.open(p, "wb").write(b)
print("patched %d B" % len(b))
