# -*- coding: utf-8 -*-
"""v2293 注释瘦身：只删「旧臂版本横幅」注释行（与 slim_flat3 同一把刀，指向 v2293 包）。

为什么要第二刀：v2293 打开了 ignSame 通路（+1 889 B 代码/注释），4 文件预算 386 000 B
只剩 809 B ⇒ 必须从「不含 v2293 新代码」的旧版横幅里割。

约束（与 slim_flat3 逐条相同）：
  * 只删「整行、strip 后以 // 开头、含旧版本 tag、含 '===' 」的行；
  * 绝不碰平板臂区间（用标记动态定位，不写死行号）；
  * 写回前先算好新文本，最后统一写；写完复核 CRLF=0 / BOM=0 / 字节数。
"""
import io
import re
import sys

P = r'ops\radius\v2293-flat-idx-unblock\op_kernel\radius.cpp'
BUDGET = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
DRY = '--apply' not in sys.argv

s = io.open(P, encoding='utf-8', newline='').read()
buf = s.encode('utf-8')
L = s.split('\n')
TAG = re.compile(r'\[?v(17|18|19|20|21|22[0-6])[0-9]{2}')

# --- 动态定位平板臂区间（含投票块），区间内一行不动 ---
a0 = next(i for i, l in enumerate(L) if 'inline void RadiusFlatAnd4(' in l)
a1 = next(i for i, l in enumerate(L) if 'if (all) { return false; }' in l and i > a0)
lo, hi = a0 + 1, a1 + 4

cand = []
for i, l in enumerate(L):
    ln = i + 1
    t = l.strip()
    if not (lo <= ln <= hi) and t.startswith('//') and '===' in t and TAG.search(t):
        cand.append((len(l.encode('utf-8')) + 1, ln))
cand.sort(reverse=True)

cut, drop = 0, []
for b, ln in cand:
    if cut >= BUDGET:
        break
    cut += b
    drop.append(ln)
dropset = set(drop)
new = '\n'.join(l for i, l in enumerate(L) if (i + 1) not in dropset)
nb = new.encode('utf-8')

print('臂区间行号 %d..%d（保留）' % (lo, hi))
print('删除 %d 行 = %d B；文件 %d -> %d B' % (len(drop), cut, len(buf), len(nb)))
print('删除行号:', sorted(drop))
assert len(nb) < len(buf), 'no progress'
assert '\r' not in new
assert nb.startswith(b'\xef\xbb\xbf') == buf.startswith(b'\xef\xbb\xbf')
if DRY:
    print('DRY-RUN（加 --apply 才写）')
    sys.exit(0)
io.open(P, 'w', encoding='utf-8', newline='\n').write(new)
chk = io.open(P, 'rb').read()
print('after', len(chk), 'CRLF', chk.count(b'\r\n'), 'BOM', chk[:3] == b'\xef\xbb\xbf')
assert chk == nb
