# -*- coding: utf-8 -*-
import io
p = 'build/refsdeep/_trunc.py'
s = io.open(p, encoding='utf-8', newline='').read()
old = u'**没有一份 `.py`/`.cpp` 实现**（本文 §5 的路径清单由 `_trunc.py` 从 `build/refs_jsonl/entries.tsv` 重算）。'
new = u'**没有一份 `.py`/`.cpp` 实现**（清单来源：对 `build/refs_jsonl/entries.tsv` 做 `grep -i radius`，落盘 `build/refsdeep/_radius_paths.txt`）。'
assert old in s, 'old not found'
io.open(p, 'w', encoding='utf-8', newline='\n').write(s.replace(old, new))
print('ok')
