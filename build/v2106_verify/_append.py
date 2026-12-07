# -*- coding: utf-8 -*-
import io, re
BT = chr(96)
p = 'ops/radius/v2106-csr-runmerge-firstk/NOTES.md'
t = io.open(p, encoding='utf-8').read().rstrip('\n')
add = io.open('build/v2106_verify/_n8.md', encoding='utf-8').read().rstrip('\n')
bad = [ln for ln in add.split('\n') if ln.count("'") % 2]
if bad:
    print('ODD:', bad[:5]); raise SystemExit(3)
add = re.sub(r"'([^'\n]{1,90})'", lambda m: BT + m.group(1) + BT, add)
out = t + '\n' + add + '\n'
io.open(p, 'w', encoding='utf-8', newline='\n').write(out)
print('final %d B, %d lines, quotes left=%d' % (len(out.encode('utf-8')), out.count('\n'), out.count("'")))
