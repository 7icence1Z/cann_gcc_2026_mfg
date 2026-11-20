# -*- coding: utf-8 -*-
"""编号勘误第 2 段：只补 `v354 NOTES` 与 `QUEUE` 里剩下的几处（AGENTS 已在上一脚本改完）。"""
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'


def fix(path, pairs):
    p = ROOT + '\\' + path
    t = io.open(p, encoding='utf-8', newline='').read()
    assert '\r' not in t
    for a, b in pairs:
        n = t.count(a)
        assert n == 1, '%s: %r 出现 %d 次' % (path, a[:40], n)
        t = t.replace(a, b)
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    assert not ctrl
    io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
    print('%-38s %6d B' % (path, len(t.encode('utf-8'))))


fix(r'ops\radius\v354-al256\NOTES.md', [
    ('**第 152 炮**：sid `6aff7e8185ad43bbe052277b`', '**第 151 炮**：sid `6aff7e8185ad43bbe052277b`'),
    ('第 153 炮 `v355-mkword-novec` 就是那最后一步二分',
     '第 152 炮 `v355-mkword-novec` 就是那最后一步二分'),
    ('与第 147/148/149/150 炮**同一个读数**', '与第 146/147/148/149/150 炮**同一个读数**'),
])

fix(r'build\overnight\QUEUE_1120.md', [
    ('### 7.10.13 第 152 炮实测 + 第 153 炮预登记（2026-11-20 07:0x）',
     '### 7.10.13 第 151 炮实测 + 第 152 炮预登记（2026-11-20 07:0x）\n\n'
     '> ⚠️ **编号勘误**：`build/shotlog.tsv` 是唯一台账，现 **151 条数据行 ⇒ 共 151 炮**'
     '（此前有把“行数含表头 152”当成“152 炮”的错法）。⇒ **`v354-al256` = 第 151 炮**、'
     '`v355-mkword-novec` = **第 152 炮**。§7.10.11 / §7.10.12 里把 `v354` 写作“第 152 炮”，'
     '读到时**一律按 151 理解**；那里的“第 150/151 炮”指 `v350`/`v351`。'
     '当日额度：11-20 已发 **15 发**（137–151），**剩 35**。'),
    ('#### 第 152 炮 `v354-al256`：**崩了，而且这次崩得有信息量**',
     '#### 第 151 炮 `v354-al256`：**崩了，而且这次崩得有信息量**'),
    ('#### 第 153 炮预登记：`v355-mkword-novec`', '#### 第 152 炮预登记：`v355-mkword-novec`'),
])
print('done')
