# -*- coding: utf-8 -*-
# [v2597-c3vec] 探针锚①：注释标题随单落点改写而变（批缓冲 -> burst UB 缓冲）
import io

p = r'build/v2597_probe.py'
t = io.open(p, encoding='utf-8', newline='').read()
old = '// ===== [v2597 · 本包唯一机制变量] 命中行「整行向量写回」的批缓冲 ====='
assert t.count(old) == 2, t.count(old)
t = t.replace(old, '// ===== [v2597 · 本包唯一机制变量] 命中行「整行向量写回」（落点 = burst UB 缓冲）=====')
io.open(p, 'w', encoding='utf-8', newline='').write(t)
print('anchor① fixed')
