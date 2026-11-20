# -*- coding: utf-8 -*-
"""把 mk34x.py 里**误插到 mk346 尾部**的 [146] dtype 修块搬到 mk347 尾部（一次性搬移脚本）。"""
import io

P = 'build/research/2dtile/mk34x.py'
s = io.open(P, encoding='utf-8', newline='').read()

start = s.index('    # ---- [第 146 炮] dtype 合法性批量修')
end_anchor = "src = subn(src, 'GatherMask(sel, ix, mk32', 'GatherMask(sel, ixs, mk32', 6, 'gmask')\n"
end = s.index(end_anchor) + len(end_anchor)
block = s[start:end]
assert block.count('subn(') == 7, block.count('subn(')

s = s[:start] + s[end:]

# mk347 的写入点：mk347 里 `wr(kp, src)` 紧跟 `def mk346():`
dst_anchor = '    wr(kp, src)\n    return os.path.basename(dst), kp\n'
assert s.count(dst_anchor) == 2, s.count(dst_anchor)
i = s.index(dst_anchor)          # 第一个 = mk347
s = s[:i] + block + s[i:]

io.open(P, 'w', encoding='utf-8', newline='\n').write(s.replace('\r\n', '\n'))
print('moved: block %d chars into mk347' % len(block))
for ln, line in enumerate(s.split('\n'), 1):
    if line.startswith('def ') or '第 146 炮' in line or 'gmask' in line:
        print('%5d: %s' % (ln, line.strip()[:80]))
