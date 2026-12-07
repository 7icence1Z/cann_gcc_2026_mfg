# -*- coding: utf-8 -*-
import io

p = 'build/v2098_us4/asm_v2098.py'
s = io.open(p, encoding='utf-8', newline='').read()

old_pkg = ("PKG = {'child': os.path.join(ROOT, 'ops', 'radius', 'v2098-us4-break6'),\n"
           "       't2': os.path.join(ROOT, 'ops', 'radius', 'v2095-combo-qbt-us4'),\n"
           "       'parent': os.path.join(ROOT, 'ops', 'radius', 'v2072-t11-combo')}")
new_pkg = ("PKG = {'child': os.path.join(ROOT, 'ops', 'radius', 'v2098-us4-break6'),\n"
           "       'parent': os.path.join(ROOT, 'ops', 'radius', 'v2095-combo-qbt-us4')}")
assert old_pkg in s
s = s.replace(old_pkg, new_pkg)

i = s.index('CLAIMS = {')
k = s.index("('child', 'parent', False, '\u4eea\u5668\u7075\u654f\u5ea6')", i)
j = s.index('}', k) + 1
new_cl = (
    "CLAIMS = {\n"
    "    #   v2098 \u53ea\u6539 `SMALL_US == 1` \u7684\u8def\u5f84\uff08`RadiusSmallDirect` + "
    "\u5165\u53e3 32 \u4f4d\u7b97\u672f + host cap\uff09\n"
    "    #   \u21d2 `SMALL_US == 0` \u7684\u4e24\u4e2a\u5b9e\u4f8b\uff08c3/c4/c5/c6 \u7528\u7684\uff09"
    "\u673a\u5668\u7801\u5fc5\u987b\u4e0e\u7236\u5305 v2095 **\u9010\u5b57\u76f8\u540c**\u3002\n"
    "    'c4c5': [('child', 'parent', True,  'c4/c5 = v2095 \u673a\u5668\u7801\uff08\u672c\u5305\u4e0d\u78b0 SMALL_US==0\uff09')],\n"
    "    'c3c6': [('child', 'parent', True,  'c3/c6 = v2095 \u673a\u5668\u7801\uff08\u672c\u5305\u4e0d\u78b0 SMALL_US==0\uff09')],\n"
    "    'us':   [('child', 'parent', False, '\u9633\u6027\u5bf9\u7167\uff1a\u00b5s \u5b9e\u4f8b\u786e\u88ab v2098 \u7684\u6539\u52a8\u770b\u89c1')],\n"
    "}"
)
s = s[:i] + new_cl + s[j:]
s = s.replace("    t2     = ops/radius/v2095-combo-qbt-us4      (T2 only; T18 judge-verified 8/8)\n", "")
s = s.replace("    child  = ops/radius/v2098-us4-break6   (T2 + T4\u2212L2a)",
              "    child  = ops/radius/v2098-us4-break6   (v2095 + \u00b5s \u683c\u62c6\u5730\u677f)")
s = s.replace("    parent = ops/radius/v2072-t11-combo       (clean baseline)",
              "    parent = ops/radius/v2095-combo-qbt-us4   (\u76f4\u63a5\u7236\u5305)")
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ok, %d bytes' % len(s))
print(s[600:2200])
