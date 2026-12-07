# -*- coding: utf-8 -*-
r"""shots.py —— 从 build\shotlog.tsv 里按变体前缀/关键字抽行，写成 UTF-8 markdown。

用法：
    python -B build\revive-instr\shots.py v870 v810 v1004 --out build\revive-instr\_shots.md
    python -B build\revive-instr\shots.py --grep 体积税
"""
import io
import sys

LOG = r'build\shotlog.tsv'


def main():
    args = sys.argv[1:]
    out = None
    if '--out' in args:
        i = args.index('--out')
        out = args[i + 1]
        del args[i:i + 2]
    grep = None
    if '--grep' in args:
        i = args.index('--grep')
        grep = args[i + 1]
        del args[i:i + 2]
    rows = io.open(LOG, 'r', encoding='utf-8', newline='').read().split('\n')
    buf = []
    for ln in rows:
        f = ln.split('\t')
        if len(f) < 6:
            continue
        if grep:
            if grep not in ln:
                continue
        elif f[1].split('-')[0] not in args:
            continue
        buf.append('### `%s`  %s' % (f[1], f[0]))
        buf.append('')
        buf.append('- sid `%s`' % f[2])
        buf.append('- case1 `%s` / case2 `%s` / cases3to8 `%s`' % (f[3], f[4], f[6] if len(f) > 6 else ''))
        buf.append('')
        for seg in f[5].split('\n'):
            buf.append('> ' + seg)
        buf.append('')
    txt = '\n'.join(buf)
    if out:
        io.open(out, 'w', encoding='utf-8', newline='\n').write(txt)
    else:
        sys.stdout.write(txt)


if __name__ == '__main__':
    main()
