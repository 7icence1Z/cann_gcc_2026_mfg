# -*- coding: utf-8 -*-
import io
p = 'ops/radius/v158-fillprobe/NOTES.md'
t = io.open(p, encoding='utf-8').read()
t = t.replace('## 判定表（每炮重新随机', '## 预期（prediction）\n\n若我们填充率 z = 0.4125 ⇒ 读数约 0.225；若 z = 1.0 ⇒ 约 0.51875；若一个槽都没填 ⇒ 0.01875。\n一行判据：**读数 < 0.49 就说明我们填得比 golden（98.125%）少**。\n\n## 读法（how to read）\n\nz = 2p - 0.0375，逐档见下表。门控未触发时（用例 1）读数应仍为 1.0（Pass）。\n\n## 判定表（每炮重新随机', 1)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('ok')
