# -*- coding: utf-8 -*-
"""Add the inline caveat to FACTS.md §57.2: only ONE of the three anchors is a measurement,
and the whole closed form is now void under the max law."""
import hashlib
import io
import os
import zlib

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(ROOT, '..', '..', '..'))
p = os.path.join(REPO, 'FACTS.md')

txt = io.open(p, encoding='utf-8', newline='').read()
n0 = len(open(p, 'rb').read())

HEAD = '### \u00a757.2 \u2605\u2605\u2605\u2605\u2605 `cellsrow` \u7684\u4e09\u951a\u95ed\u5f0f\uff1a`E(T, al) = 219 + 292/T + 0.252\u00b7al`\n'
assert txt.count(HEAD) == 1, 'heading count=%d' % txt.count(HEAD)
NOTE = HEAD + """
> **\U0001f534 2026-11-26 07:3x \u4e24\u6761\u9898\u6ce8\uff0c\u8bfb\u4e0b\u9762\u7684\u8868\u4e4b\u524d\u5fc5\u987b\u5148\u8bfb\uff1a**
> 1. **\u300c\u4e09\u4e2a\u951a\u5168\u90e8 0.0% \u547d\u4e2d\u300d\u662f\u5faa\u73af\u8bba\u8bc1\u7684\u5047\u8c61\u3002** \u4e09\u4e2a\u951a\u91cc**\u53ea\u6709 `E(1,512)` \u662f\u5b9e\u6d4b**\uff08`rowcov` \u786c\u8ba1\u6570\uff09\uff1b`656.1` \u662f \u00a756.2 \u7684**\u9884\u6d4b**\u3001`421.0` \u662f `wfloor` \u7684**\u9884\u6d4b**\u3002\u62ff\u4e00\u4e2a\u6d4b\u91cf\u70b9\u52a0\u4e24\u4e2a\u81ea\u5df1\u7684\u9884\u6d4b\u53bb\u9a8c\u81ea\u5df1\u7684\u62df\u5408\u5f0f\uff0c\u547d\u4e2d\u7387\u4e0d\u662f\u8bc1\u636e\u3002
> 2. **\u5728 `max(73, 0.036\u00b7al)` \u4e0b\uff0c\u8fd9\u4e2a\u95ed\u5f0f\u6574\u5f0f\u4f5c\u5e9f\u3002** `292/T` \u4e0e `0.252\u00b7al` \u4e24\u4e2a\u7cfb\u6570\u90fd\u662f**\u52a0\u6cd5\u5f0f\u5f8b\u7684\u4ea7\u7269**\uff1b\u5728 `max` \u4e0b\u53ea\u8981 `al \u2264 2 027.8`\uff08c4/c1/c7 \u5168\u5728\u6b64\u5217\uff09op \u4ef7\u6052\u4e3a 73\uff0c**\u4e0d\u968f `al` \u4e5f\u4e0d\u968f `T` \u53d8** \u21d2 `E(1,512) = 7 \u00d7 73 = 511`\uff0c\u800c\u5b9e\u6d4b **640**\uff0c\u6b8b **129\uff0820%\uff09\u65e0\u5f52\u5c5e**\u3002
> **\u21d2 \u672c\u8282\u4fdd\u7559\u4e0b\u6765\u7684\u53ea\u6709\u300c\u53ea\u6709 c4 \u4e00\u683c\u3001\u5929\u82b1\u677f \u2248 +0.20 \u5747\u5206\uff0c\u6240\u4ee5\u4e0d\u5efa\u300d\u8fd9\u4e2a\u5224\u8bcd\u65b9\u5411\u3002`TMAX.md` \u91cc\u90a3\u4e2a\u300c\u4e09\u951a 0.0%\u300d\u5df2\u4f5c\u5e9f\uff08\u89c1 `\u00a758.6` \u4e0e `\u00a760.5`\uff09\u3002
"""
txt = txt.replace(HEAD, NOTE, 1)

io.open(p, 'w', encoding='utf-8', newline='\n').write(txt)
raw = open(p, 'rb').read()
t2 = raw.decode('utf-8')
ctrl = [c for c in t2 if ord(c) < 0x20 and c not in '\n\t']
print('FACTS.md %d -> %d B (net %+d)  lines %d  CRLF=%d ctrl=%d'
      % (n0, len(raw), len(raw) - n0, raw.count(b'\n'), raw.count(b'\r\n'), len(ctrl)))
print('md5=%s' % hashlib.md5(raw).hexdigest().upper())
