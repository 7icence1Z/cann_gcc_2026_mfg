# -*- coding: utf-8 -*-
"""修断链：只在该目标在仓库里唯一存在时才改写相对路径；找不到就报告，绝不瞎猜。
先 dry-run 打印，再落盘。
"""
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
LINK_RE = re.compile(r'(\[[^\]]*\]\()([^)\s]+?)((?:\s+"[^"]*")?\))')

FILES = [
    'ops/radius/SHOTS.md',
    'ops/radius/LEDGER.md',
    'build/overnight/ARCHIVE_AGENTS_1119.md',
    'build/overnight/ARCHIVE_AGENTS_1118.md',
    'build/overnight/ARCHIVE_1117_S04.md',
    'build/retro/CORRECTION_1118_16xx.md',
    'build/retro/RETRO_1118.md',
    'build/retro/EVID_1118_17xx.md',
    'build/DOCS_INDEX.md',
    'build/audit/DOC_AUDIT_1119.md',
]
for dirpath, _, filenames in os.walk(os.path.join(ROOT, 'ops', 'radius')):
    if 'NOTES.md' in filenames:
        p = os.path.join(dirpath, 'NOTES.md')
        FILES.append(os.path.relpath(p, ROOT).replace(os.sep, '/'))

FILES = list(dict.fromkeys(FILES))


def resolve(d, tgt):
    """返回唯一存在的目标绝对路径；无解或歧义返回 (None, 原因)。"""
    cands = []
    for base in [ROOT, d, os.path.dirname(d), os.path.join(ROOT, 'build'), os.path.join(ROOT, 'ops')]:
        c = os.path.normpath(os.path.join(base, tgt.replace('/', os.sep)))
        if os.path.exists(c) and c not in cands:
            cands.append(c)
    if len(cands) == 1:
        return cands[0], None
    if not cands:
        return None, '仓库里找不到该目标'
    return None, '歧义：%d 个候选' % len(cands)


def main(apply):
    total_fix = total_bad = 0
    for rel in FILES:
        p = os.path.join(ROOT, rel.replace('/', os.sep))
        if not os.path.exists(p):
            print('!! 缺失 %s' % rel)
            continue
        with io.open(p, 'r', encoding='utf-8', newline='') as f:
            lines = f.read().split('\n')
        d = os.path.dirname(p)
        changed = []
        in_fence = False
        for i, line in enumerate(lines):
            if line.lstrip().startswith('```'):
                in_fence = not in_fence
                continue
            if in_fence or '](' not in line:
                continue

            def sub(m):
                pre, tgt, post = m.group(1), m.group(2), m.group(3)
                if tgt.startswith(('http://', 'https://', 'mailto:', '#', '<')):
                    return m.group(0)
                anchor = ''
                if '#' in tgt:
                    tgt, anchor = tgt.split('#', 1)
                    anchor = '#' + anchor
                if not tgt:
                    return m.group(0)
                cur = os.path.normpath(os.path.join(d, tgt.replace('/', os.sep)))
                if os.path.exists(cur):
                    return m.group(0)
                found, why = resolve(d, tgt)
                if found is None:
                    changed.append(('BAD', tgt, why))
                    return m.group(0)
                newrel = os.path.relpath(found, d).replace(os.sep, '/')
                changed.append(('FIX', tgt, newrel))
                return pre + newrel + anchor + post

            lines[i] = LINK_RE.sub(sub, line)
        fixes = [c for c in changed if c[0] == 'FIX']
        bads = [c for c in changed if c[0] == 'BAD']
        if fixes or bads:
            print('\n%s' % rel)
            for _, old, new in fixes:
                print('  FIX  %-46s -> %s' % (old, new))
            for _, old, why in bads:
                print('  BAD  %-46s    %s' % (old, why))
        total_fix += len(fixes)
        total_bad += len(bads)
        if apply and fixes:
            txt = '\n'.join(lines)
            bad = [c for c in txt if ord(c) < 0x20 and c != '\n']
            assert not bad, rel
            with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
                f.write(txt)

    print('\n合计: 可修 %d，修不了 %d  %s' % (total_fix, total_bad, '(已落盘)' if apply else '(dry-run)'))
    return total_bad


if __name__ == '__main__':
    apply = '--apply' in sys.argv
    sys.exit(1 if main(apply) else 0)
