# -*- coding: utf-8 -*-
"""把 v2393-nohist 的 prepSkip 谓词换成已证命中判题 c4 的那一条。"""
import io, hashlib, os
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
p = os.path.join(ROOT, 'ops', 'radius', 'v2393-nohist', 'op_kernel', 'radius.cpp')
raw = io.open(p, 'rb').read()
assert b'\r' not in raw
t = raw.decode('utf-8')
OLD = u"const bool prepSkip = (DD == 2) && !FP16 && !kW && (a.k >= 64) && (a.n >= 16384) && (a.m >= 4096);"
NEW = u"const bool prepSkip = (DD == 2) && !FP16 && (a.n >= 16384) && (a.m > 1600);"
assert t.count(OLD) == 1, t.count(OLD)
t = t.replace(OLD, NEW)
# 同步改掉声明上方那句注释里的 !kW 说明
t = t.replace(u"// [v2393-nohist · 仪器]", u"// [v2393-nohist · 仪器 · 闸已换成直读量]", 1)
b = t.encode('utf-8')
io.open(p, 'wb').write(b)
print("kernel %d B (was %d, %+d)  md5 %s" % (len(b), len(raw), len(b)-len(raw), hashlib.md5(b).hexdigest()))
for rel in [r'op_host\radius.cpp', r'op_kernel\radius_tiling.h', r'op_kernel\tiling_key_radius.h']:
    bb = io.open(os.path.join(ROOT, 'ops', 'radius', 'v2393-nohist', rel), 'rb').read()
    print("  %-30s %8d B md5 %s" % (rel, len(bb), hashlib.md5(bb).hexdigest()))
tot = sum(os.path.getsize(os.path.join(ROOT,'ops','radius','v2393-nohist',r)) for r in
          [r'op_kernel\radius.cpp', r'op_host\radius.cpp', r'op_kernel\radius_tiling.h', r'op_kernel\tiling_key_radius.h'])
tt = t
print("合计 %d B  CRLF=%d FFFD=%d ctrl=%d" % (tot, tt.count('\r\n'), tt.count('\ufffd'),
      sum(1 for c in tt if ord(c) < 32 and c not in '\n\t')))
