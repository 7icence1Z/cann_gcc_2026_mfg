# -*- coding: utf-8 -*-
"""_aligngrep.py —— (a) 本仓里关于「GM 基址 / 输出张量 / aclrtMalloc 对齐」的既有说法。

只读，不改任何文件。命中的三条线索：
  1. `GM_ADDR` + 「对齐」
  2. `aclrtMalloc` + 「对齐」（框架侧分配保证）
  3. 「dbppad / DataCopyPad」+ 「对齐」（我们自己写过的证据）
"""
import io
import os

ROOTS = ('refs', 'docs', 'build', 'ops', '2_roxy', 'handoff', 'tools')
EXTS = ('.md', '.cpp', '.h', '.hpp', '.py', '.txt')
KEYS = (
    (u'GM_ADDR', u'\u5bf9\u9f50'),
    (u'aclrtMalloc', u'\u5bf9\u9f50'),
    (u'DataCopyPad', u'\u5bf9\u9f50'),
    (u'\u57fa\u5740', u'32'),
)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_align_grep.txt')


def main():
    hits = []
    for root in ROOTS:
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if d not in ('.git', 'node_modules')]
            for f in fn:
                if not f.lower().endswith(EXTS):
                    continue
                p = os.path.join(dp, f)
                try:
                    s = io.open(p, encoding='utf-8', errors='ignore', newline='').read()
                except Exception:
                    continue
                for ln, line in enumerate(s.split(chr(10)), 1):
                    for a, b in KEYS:
                        if a in line and b in line:
                            hits.append(u'%s:%d: %s' % (p, ln, line.strip()[:160]))
                            break
    io.open(OUT, 'w', encoding='utf-8', newline=chr(10)).write(chr(10).join(hits))
    print(u'%d \u547d\u4e2d -> %s' % (len(hits), OUT))


main()
