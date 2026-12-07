# -*- coding: utf-8 -*-
"""核对：① 自洽检查行是否真的逐位相等；② NOTES 正文汉字数（不含表格/代码）。"""
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))


def slurp(p):
    b = open(p, 'rb').read()
    if b[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return b.decode('utf-16', 'replace')
    return b.decode('utf-8-sig', 'replace')


print('--- 自洽检查行 ---')
for ln in slurp(os.path.join(HERE, '_run_all.txt')).split('\n'):
    s = ln.strip()
    if s.startswith('\u81ea\u6d3d') or s.startswith('\u03a3_q c_q'):
        print('  ' + s)

print('')
print('--- NOTES 规模 ---')
txt = open(os.path.join(HERE, 'NOTES.md'), encoding='utf-8').read()
lines = txt.split('\n')
prose, table = [], []
for ln in lines:
    (table if ln.lstrip().startswith('|') else prose).append(ln)
body = '\n'.join(prose)
cjk = len(re.findall(r'[\u4e00-\u9fff]', body))
print('  正文汉字 = %d（表格行 %d 行已排除）' % (cjk, len(table)))
print('  正文非空行 = %d，全文字符 = %d' % (sum(1 for l in prose if l.strip()), len(txt)))

# --- 续节单独计数（`## § 续` 之后） ---
i = txt.find('## \u00a7 \u7eed')
if i >= 0:
    tail = txt[i:].split('\n')
    tp = [l for l in tail if not l.lstrip().startswith('|')]
    print('  续节正文汉字 = %d（表格 %d 行排除）'
          % (len(re.findall(r'[\u4e00-\u9fff]', '\n'.join(tp))),
             len(tail) - len(tp)))
print('  CR / 控制字符 = %d / %d'
      % (txt.count('\r'), sum(1 for c in txt if ord(c) < 0x20 and c not in '\n\t')))
