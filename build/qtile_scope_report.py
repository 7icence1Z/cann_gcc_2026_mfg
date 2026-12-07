# -*- coding: utf-8 -*-
"""qtile_scope_report.py —— 只读分析：把 check_scope 的 60 条截断补全，并按桶归类。

只读 handoff/gpt/BASE.*（21:37:00 拍的基线）与工作区，不写任何受控文件。输出：
  1) 受控文件 md5 变化 / 删除
  2) 越界【新增】与【改动】按桶统计（check_scope 正文只打每类前 60 条）
  3) 我 qtile 的条目全量（证明"我的改动一条都不在越界区"）
"""
import gzip
import hashlib
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 默认读 handoff/gpt；也可显式指定某个备份基线目录（如 handoff/gpt/_BASE_2137_backup）
GPT = (sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'handoff', 'gpt'))
NEW_VARIANT_RE = re.compile(r'^ops/radius/v\d+[0-9A-Za-z_.-]*/')


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def bucket(p):
    if p.startswith('ops/radius/v680-qtile1') or p.startswith('ops/radius/v681-qtile8') \
            or p.startswith('ops/radius/v682-qtile8on') or p.startswith('build/qtile'):
        return 'MINE'
    if p.startswith('build/research/2dtile/_suite/'):
        return 'shared-scratch _suite'
    m = re.match(r'^ops/radius/(v\d+[^/]*)/', p)
    if m:
        return 'pkg ' + m.group(1)
    if p.startswith('build/'):
        return 'build/*'
    if p.startswith('handoff/gpt/'):
        return 'handoff/gpt'
    return 'other'


def main():
    base = json.load(io.open(os.path.join(GPT, 'BASE.json'), encoding='utf-8'))
    trk = {}
    with gzip.open(os.path.join(GPT, 'BASE.tracked.gz'), 'rt', encoding='utf-8') as f:
        for ln in f:
            h, p = ln.rstrip('\n').split('\t', 1)
            trk[p] = h
    lst = {}
    with gzip.open(os.path.join(GPT, 'BASE.list.gz'), 'rt', encoding='utf-8') as f:
        for ln in f:
            p, sz, mt = ln.rstrip('\n').split('\t')
            lst[p] = (int(sz), int(mt))
    print('baseline: head=%s branch=%s  tracked=%d  listed=%d'
          % (str(base.get('head', '?'))[:10], base.get('branch'), len(trk), len(lst)))

    chg, dele = [], []
    for p, h in trk.items():
        fp = os.path.join(ROOT, p)
        if not os.path.isfile(fp):
            dele.append(p)
        elif md5(fp) != h:
            chg.append(p)

    now = []
    for root, dirs, files in os.walk(ROOT):
        rel = os.path.relpath(root, ROOT).replace('\\', '/')
        dirs[:] = [d for d in dirs if d != '.git']
        dirs[:] = [d for d in dirs if (rel + '/' + d).lstrip('./') != 'handoff/gpt']
        for fn in files:
            fp = os.path.join(root, fn)
            rp = os.path.relpath(fp, ROOT).replace('\\', '/')
            try:
                st = os.stat(fp)
            except OSError:
                continue
            now.append((rp, st.st_size, st.st_mtime_ns))
    now.sort()

    newf = [rp for rp, _, _ in now if rp not in lst]
    modf = [rp for rp, sz, mt in now if rp in lst and lst[rp] != (sz, mt)]

    def allowed_new(p):
        return p.startswith('handoff/gpt/') or p.startswith('build/') or bool(NEW_VARIANT_RE.match(p))

    bad_new = [p for p in newf if not allowed_new(p)]
    bad_mod = [p for p in modf if not p.startswith('handoff/gpt/')]

    print('\n受控 md5 变化 %d，删除 %d' % (len(chg), len(dele)))
    print('新增 %d（越界 %d），size/mtime 变化 %d（越界 %d）'
          % (len(newf), len(bad_new), len(modf), len(bad_mod)))

    for tag, pl in (('新增·越界', bad_new), ('改动·越界', bad_mod),
                    ('受控 md5 变化', chg), ('删除', dele), ('我的全部改动', [p for p in newf + modf if bucket(p) == 'MINE'])):
        c = {}
        for p in pl:
            c[bucket(p)] = c.get(bucket(p), 0) + 1
        print('\n[%s] %d 条' % (tag, len(pl)))
        for k in sorted(c, key=lambda x: -c[x]):
            print('   %-28s %d' % (k, c[k]))
        if tag in ('新增·越界', '改动·越界', '受控 md5 变化'):
            for p in pl[:12]:
                print('      - %s' % p)
            if len(pl) > 12:
                print('      ... 共 %d' % len(pl))
        else:
            for p in pl:
                print('      + %s' % p)
    return 0


if __name__ == '__main__':
    sys.exit(main())
