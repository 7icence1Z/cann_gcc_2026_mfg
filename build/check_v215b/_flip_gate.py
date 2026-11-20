# -*- coding: utf-8 -*-
"""把 v215b-case2 的 kInstrGateOn 改成指定值（0/1），打印改前/改后 md5 与 CRLF 数。
用法：python build/check_v215b/_flip_gate.py 0
"""
import hashlib
import re
import sys
from pathlib import Path

K = Path(__file__).resolve().parents[2] / 'ops' / 'radius' / 'v215b-case2' / 'op_kernel' / 'radius.cpp'
val = sys.argv[1]
raw = K.read_bytes()
old_md5 = hashlib.md5(raw).hexdigest()
crlf0 = raw.count(b'\r\n')
txt = raw.decode('utf-8')
m = re.search(r'(constexpr int64_t kInstrGateOn\s*=\s*)(\d+)(;)', txt)
if not m:
    raise SystemExit('找不到 kInstrGateOn')
old = m.group(2)
new = (txt[:m.start(2)] + val + txt[m.end(2):])
data = new.encode('utf-8')
crlf1 = data.count(b'\r\n')
if crlf1 != crlf0:
    raise SystemExit('CRLF 会变（%d -> %d），拒绝写' % (crlf0, crlf1))
K.write_bytes(data)
print('kInstrGateOn %s -> %s' % (old, val))
print('md5 %s -> %s' % (old_md5, hashlib.md5(K.read_bytes()).hexdigest()))
print('CRLF %d 处' % crlf1)
