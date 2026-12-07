# -*- coding: utf-8 -*-
"""通用文档体检：字节/行/CRLF/控制字符/段落内 ** 奇偶/star4。用法：_r6chk.py <file> [file...]"""
import sys

BAD = 0
for path in sys.argv[1:]:
    raw = open(path, 'rb').read()
    text = raw.decode('utf-8')
    crlf = raw.count(b'\r\n')
    ctrl = [c for c in text if ord(c) < 0x20 and c not in '\n\t']
    lines = text.split('\n')
    star4 = text.count('****')
    # 段落 = 以空行分隔的块（比逐行严，比全文松：处理跨行加粗）
    paras, cur = [], []
    for ln in lines:
        if ln.strip() == '':
            if cur:
                paras.append('\n'.join(cur)); cur = []
        else:
            cur.append(ln)
    if cur:
        paras.append('\n'.join(cur))
    bad = []
    for i, p in enumerate(paras):
        n = p.count('**')
        if n % 2:
            head = p.split('\n')[0][:60]
            bad.append((i, n, head))
    print('%s  %d B  %d lines  CRLF=%d  ctrl=%d  star4=%d  paras=%d  unbalanced=%d'
          % (path, len(raw), len(lines), crlf, len(ctrl), star4, len(paras), len(bad)))
    for i, n, head in bad:
        BAD += 1
        print('   paras[%d] ** x%d  %s' % (i, n, head))
sys.exit(1 if BAD else 0)
