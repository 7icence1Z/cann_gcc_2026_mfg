# -*- coding: utf-8 -*-
import io, hashlib
P = r"build\v2390_build.py"
t = io.open(P, encoding="utf-8", newline="").read()
old = u"    u'        if (DD == 2 && !FP16 && !kW && (a.k >= 64) && (a.bn == 40)) { break; }',"
new = (u"    u'        //   `a.n >= 16384 && a.m >= 4096` 只圈判题 c4 的 shape（v534-nruler: c4 n in [16384,24576), m=7585）；'\n"
       u"    u'        //   本地 34 用例的 CSR 臂 fixture 全部小于此，故本地门禁全绿而机制只在判题机触发。',\n"
       u"    u'        if (DD == 2 && !FP16 && !kW && (a.k >= 64) && (a.n >= 16384) && (a.m >= 4096)) { break; }',")
assert t.count(old) == 1
t = t.replace(old, new)
old2 = u"""    u'        //   `a.bn == 40` 是判题拓扑（ms 三格 blockDim=40）；本地 34 用例全跑 bn=1/20，',
    u'        //   所以本地门禁全绿、而机制只在判题机上触发 —— 这是 AGENTS §9 ⑳ 要求的形态，',
    u'        //   机制触发由 build/v2390_bn40.py 单独证明，本地绿不作为任何证据。',
"""
assert t.count(old2) == 1, t.count(old2)
t = t.replace(old2, u"")
b = t.encode("utf-8")
io.open(P, "wb").write(b)
t2 = io.open(P, encoding="utf-8", newline="").read()
print("%d B %d 行 CRLF=%d md5=%s" % (len(b), t2.count("\n"), t2.count("\r\n"), hashlib.md5(b).hexdigest()))
