# -*- coding: utf-8 -*-
import io, re, sys

BT = chr(96)
parts = []
for i in range(1, 7):
    parts.append(io.open('build/v2106_verify/_n%d.md' % i, encoding='utf-8').read().rstrip('\n'))
text = '\n'.join(parts) + '\n'
text = text.replace("层次 2'", '层次 2B')          # 撇号会被当成引号
bad = [ln for ln in text.split('\n') if ln.count("'") % 2]
if bad:
    print('ODD-QUOTE LINES (%d):' % len(bad))
    for b in bad[:20]:
        print('   ', b)
    sys.exit(3)
text2 = re.sub(r"'([^'\n]{1,90})'", lambda m: BT + m.group(1) + BT, text)
io.open('ops/radius/v2106-csr-runmerge-firstk/NOTES.md', 'w', encoding='utf-8', newline='\n').write(text2)
print('written %d B, %d lines, backticks=%d' % (len(text2.encode('utf-8')), text2.count('\n'), text2.count(BT)))
print('remaining single quotes =', text2.count("'"))
