# -*- coding: utf-8 -*-
"""生成 handoff/MANIFEST.md：ours/ 与 gpt/ 两棵树（_archive / _live 折叠）。"""
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'MANIFEST.md')
FOLD = ('ours/_archive', 'ours/_live')          # 折叠展示，不逐文件列
SKIP_EXT = {'.exe', '.o', '.obj'}


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def tree(pref):
    out, folded = [], {}
    base = os.path.join(ROOT, pref)
    for root, dirs, files in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d != '_out')
        rel = os.path.relpath(root, ROOT).replace('\\', '/')
        for f in sorted(files):
            if os.path.splitext(f)[1].lower() in SKIP_EXT:
                continue
            p = os.path.join(root, f)
            rp = os.path.relpath(p, ROOT).replace('\\', '/')
            if any(rp.startswith(x + '/') for x in FOLD):
                k = next(x for x in FOLD if rp.startswith(x + '/'))
                c, b = folded.get(k, (0, 0))
                folded[k] = (c + 1, b + os.path.getsize(p))
                continue
            out.append((rp, os.path.getsize(p), md5(p)))
    return out, folded


def main():
    a, fa = tree('ours')
    b, fb = tree('gpt')
    L = ['# MANIFEST · handoff/ 文件清单', '',
         '> `ours/` 是我们的研究包（对方只读）；`gpt/` 是对方的唯一可写区；`README.md` 是导航。',
         '> 全部文本文件为 **UTF-8 + LF**。`_archive/` 与 `_live/` 已折叠（历史材料 / 平台 API dump）。',
         '', '## ours/', '', '| 文件 | 字节 | md5 |', '|---|---|---|']
    ta = 0
    for rp, sz, h in a:
        ta += sz
        L.append('| `%s` | %d | `%s` |' % (rp, sz, h))
    for k, (c, bb) in sorted(fa.items()):
        L.append('| `%s/` （折叠，%d 个文件） | %d | — |' % (k, c, bb))
        ta += bb
    L += ['', '## gpt/', '', '| 文件 | 字节 | md5 |', '|---|---|---|']
    tb = 0
    for rp, sz, h in b:
        tb += sz
        L.append('| `%s` | %d | `%s` |' % (rp, sz, h))
    for k, (c, bb) in sorted(fb.items()):
        L.append('| `%s/` （折叠，%d 个文件） | %d | — |' % (k, c, bb))
        tb += bb
    L += ['', '**ours/ 合计 %d 个文件 / %d 字节（%.0f KB）；gpt/ 合计 %d 个文件 / %d 字节（%.0f KB）。**'
          % (len(a) + sum(c for c, _ in fa.values()), ta, ta / 1024.0,
             len(b) + sum(c for c, _ in fb.values()), tb, tb / 1024.0), '']
    io.open(OUT, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
    print('MANIFEST.md: ours %d + gpt %d 条目, %d B' % (len(a), len(b), os.path.getsize(OUT)))


if __name__ == '__main__':
    main()
