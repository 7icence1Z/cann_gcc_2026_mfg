# -*- coding: utf-8 -*-
"""把「他人的 sid」从各包 NOTES.md 里去掉（`tools/shots.py collect()` 靠包内 sid 认炮，
一旦 A 包引用 B 包的 sid，按目录名排序就会把读数错记到 A 包上；本会话已踩到 v247/v267 互串）。
只改这几个指定字符串，不做其它编辑。"""
import io

EDITS = [
    ('ops/radius/v267-onecorerep/NOTES.md',
     '与 `v247-onecore`（第 32 炮，2026-11-18 10:49:43，sid `6afd124785ad43bbe01c943d`）',
     '与 `v247-onecore`（第 32 炮，2026-11-18 10:49:43；sid 记在该包自己的 NOTES 里，本文不重复写）'),
    ('ops/radius/v267-onecorerep/NOTES.md',
     '1. **sid 必须与 `6afd124785ad43bbe01c943d` 不同**；',
     '1. **sid 必须与 `v247` 那一炮不同**；'),
    ('ops/radius/v267-onecorerep/NOTES.md',
     '（第一次是 `v249-localone`，`6afd14c385ad43bbe0221561`，11:00:19，`case6` TLE、同样全表 `Skipped`）。',
     '（第一次是 `v249-localone`，11:00:19，`case6` TLE、同样全表 `Skipped`）。'),
    ('ops/radius/v247-onecore/NOTES.md',
     '`sid 6afd661785ad43bbe0cdce1e`：上游 8 个文件',
     '`v267-onecorerep` 那一炮（16:47:19）：上游 8 个文件'),
]


def main():
    for path, old, new in EDITS:
        t = io.open(path, encoding='utf-8').read()
        if old not in t:
            print('[skip] 未找到: %s  %s' % (path, old[:36]))
            continue
        io.open(path, 'w', encoding='utf-8', newline='\n').write(t.replace(old, new, 1))
        print('[ok] %s  %s' % (path, old[:36]))


if __name__ == '__main__':
    main()
