# -*- coding: utf-8 -*-
"""revive-numu / 台账读取器（只读，不写任何既有文件）

用途：
  1) 把 build/shotlog.tsv（UTF-8, tab 分隔）解析成结构化行，导出一份**可 grep 的**
     build/revive-numu/_shotlog_dump.tsv（逐格拆成 c1..c8 八列，缺失填 -）。
  2) 提供 pairwise() 做"同源两发配对"，把 Δµs / Δ% 打出来。
  3) 不做任何判断，只出数。

用法：
  python -B build/revive-numu/ledger.py dump
  python -B build/revive-numu/ledger.py pair  <A包名> <B包名>   # Δ = B − A
  python -B build/revive-numu/ledger.py show  <包名子串>
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SHOTLOG = os.path.join(ROOT, 'build', 'shotlog.tsv')
OUTDIR = os.path.join(ROOT, 'build', 'revive-numu')
DUMP = os.path.join(OUTDIR, '_shotlog_dump.tsv')

CASE_RE = re.compile(r'(\d+(?:\.\d+)?)\s*(?:us|µs)?')


def read_rows():
    txt = io.open(SHOTLOG, encoding='utf-8', errors='replace').read()
    rows = []
    for ln, raw in enumerate(txt.split('\n'), 1):
        if not raw.strip() or raw.startswith('#'):
            continue
        f = raw.split('\t')
        if len(f) < 4:
            continue
        f += [''] * (7 - len(f))
        rows.append({'ln': ln, 'time': f[0].strip(), 'variant': f[1].strip(),
                     'sid': f[2].strip(), 'c1': f[3].strip(), 'c2': f[4].strip(),
                     'note': f[5].strip(), 'rest': (f[6] if len(f) > 6 else '').strip(),
                     'raw': raw})
    return rows


def parse8(r):
    """尽力从一行里取出 8 格 µs。两种写法：
       (a) case1/case2 列里写 "Pass prec=1 8.850us"，cases3to8 列写 "3=69.754 4=... 8=..."
       (b) case1 列里整行写 "9.680 / 7.353 / 75.016 / ..."（8 个数）
    """
    out = [None] * 8
    m = re.findall(r'(\d+(?:\.\d+)?)\s*/\s*', r['c1'] + ' / ' + r['c2'])
    if r['c1'].count('/') >= 7:
        nums = re.findall(r'(\d+(?:\.\d+)?)', r['c1'])
        for i in range(min(8, len(nums))):
            out[i] = float(nums[i])
        return out
    for idx, cell in ((0, r['c1']), (1, r['c2'])):
        mm = re.search(r'(\d+(?:\.\d+)?)\s*(?:us|µs)', cell)
        if mm:
            out[idx] = float(mm.group(1))
    s = r['rest']
    for m3 in re.finditer(r'(\d)\s*=\s*[A-Za-z@]*\s*(\d+(?:\.\d+)?)', s):
        k = int(m3.group(1))
        if 1 <= k <= 8:
            out[k - 1] = float(m3.group(2))
    # "3=34.94 4=13.25 ..." 那种是分数不是 µs，用另一路：找 "3-7=PPPPP 8=P@333.209us"
    for m4 in re.finditer(r'(\d)-(\d)=([A-Za-z]+)', s):
        pass
    m5 = re.search(r'8=[A-Za-z]*@?(\d+(?:\.\d+)?)\s*(?:us|µs)', s)
    if m5 and out[7] is None:
        out[7] = float(m5.group(1))
    return out


def fmt(x):
    return '-' if x is None else ('%.3f' % x)


def do_dump():
    rows = read_rows()
    with io.open(DUMP, 'w', encoding='utf-8', newline='\n') as f:
        f.write('ln\ttime\tvariant\tsid\tc1\tc2\tc3\tc4\tc5\tc6\tc7\tc8\tn_note\n')
        for r in rows:
            v = parse8(r)
            f.write('%d\t%s\t%s\t%s\t%s\t%s\n' % (
                r['ln'], r['time'], r['variant'], r['sid'],
                '\t'.join(fmt(x) for x in v), r['note'].replace('\t', ' ')[:200]))
    print('rows=%d -> %s' % (len(rows), DUMP))


def find(sub):
    rows = read_rows()
    return [r for r in rows if sub.lower() in r['variant'].lower()]


def do_show(sub):
    for r in find(sub):
        v = parse8(r)
        print('%s  %-22s %s  %s' % (r['time'], r['variant'], r['sid'],
                                    ' / '.join(fmt(x) for x in v)))


def best(sub):
    cands = []
    for r in find(sub):
        v = parse8(r)
        cands.append((r, v))
    if not cands:
        return None
    # 取有两列(4格)都齐的那一行；同包多发取最后一行
    return cands[-1]


def do_pair(a, b):
    ra, rb = best(a), best(b)
    if not ra or not rb:
        print('MISSING %s' % (a if not ra else b))
        return
    va, vb = ra[1], rb[1]
    print('A = %-24s %s  %s' % (ra[0]['variant'], ra[0]['time'], ra[0]['sid']))
    print('B = %-24s %s  %s' % (rb[0]['variant'], rb[0]['time'], rb[0]['sid']))
    print('格   A        B        dB       dB%')
    for i in range(8):
        if va[i] is None or vb[i] is None:
            print('c%d  %-9s %-9s -' % (i + 1, fmt(va[i]), fmt(vb[i])))
            continue
        d = vb[i] - va[i]
        print('c%d  %-9.3f %-9.3f %+8.3f %+7.2f%%' % (
            i + 1, va[i], vb[i], d, 100.0 * d / va[i]))


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'dump'
    if cmd == 'dump':
        do_dump()
    elif cmd == 'show':
        do_show(sys.argv[2])
    elif cmd == 'pair':
        do_pair(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
