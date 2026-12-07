# -*- coding: utf-8 -*-
"""把 v2044 的 kernel 注释削到自定体积上限（只删**整行注释**，不动任何代码行）。

用法：python -X utf8 -B build/v2044_us4/trim.py [--target 361000] [--dry]
规则：
  ① 只考虑「去掉左边空白后以 `//` 开头」的行；
  ② 跳过含 `v2044` 的行（本包自己的改动说明必须留下）；
  ③ 跳过以 `\\` 结尾的行（避免把注释续到下一行）；
  ④ 跳过前 40 行（文件头）与 `[CORE-BEGIN]`/`[CORE-END]` 之间；
  ⑤ 从**最长**的行开始删，直到 kernel 体积 <= target。
"""
import hashlib
import io
import sys

PKG = 'ops/radius/v2044-us4-c2fix'
K = PKG + '/op_kernel/radius.cpp'
OTHER = 23563          # 另外三个文件的总字节数（构建后由 make_v2044.py 打印）

target_kernel = 361000
dry = '--dry' in sys.argv
for i, a in enumerate(sys.argv):
    if a == '--target':
        target_kernel = int(sys.argv[i + 1])

raw = io.open(K, 'rb').read()
lines = io.open(K, encoding='utf-8', newline='').read().split('\n')
print('start kernel = %d B, lines = %d, total = %d' % (len(raw), len(lines), len(raw) + OTHER))

protect = set()
for i, l in enumerate(lines):
    if 'v2044' in l:
        for j in range(max(0, i - 1), min(len(lines), i + 2)):
            protect.add(j)
inside = False
for i, l in enumerate(lines):
    if '[CORE-BEGIN]' in l:
        inside = True
    if inside:
        pass                     # v2044 是**终包**（不再被 combo 脚本注入）⇒ CORE 段注释同样可删
    if '[CORE-END]' in l:
        inside = False

cand = []
for i, l in enumerate(lines):
    s = l.lstrip()
    if not s.startswith('//'):
        continue
    if i < 40 or i in protect or len(l) < 50:
        continue
    if l.rstrip().endswith('\\'):
        continue
    cand.append((len(l) + 1, i))          # +1 = the newline

cand.sort(reverse=True)
print('candidates = %d, longest = %s' % (len(cand), [c[0] for c in cand[:5]]))

cur = len(raw)
drop = set()
for sz, i in cand:
    if cur <= target_kernel:
        break
    drop.add(i)
    cur -= sz

print('drop %d comment lines -> kernel %d B, total %d B' % (len(drop), cur, cur + OTHER))
if dry:
    for i in sorted(drop)[:8]:
        print('  e.g. line %d: %s' % (i + 1, lines[i][:100]))
    sys.exit(0)

out = [l for i, l in enumerate(lines) if i not in drop]
txt = '\n'.join(out)
assert '\r\n' not in txt
io.open(K, 'w', encoding='utf-8', newline='\n').write(txt)
nb = io.open(K, 'rb').read()
print('wrote %d B  md5 %s  total %d B' % (len(nb), hashlib.md5(nb).hexdigest(), len(nb) + OTHER))
