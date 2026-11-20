"""CPU UT 结果第一轮分析：多核不变性 + 槽位统计（不依赖 radius_ref）。

用法: python an1.py
读 build/remote/ut_out/*.out.txt
"""
import glob
import io
import os
import re
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'ut_out')


def parse_out(path):
    hdr = None
    slots = []
    with io.open(path, 'r', encoding='utf-8') as f:
        for ln in f:
            ln = ln.strip().lstrip('\ufeff')
            if not ln:
                continue
            if ln.startswith('CASE '):
                hdr = dict(re.findall(r'(\w+)=(\S+)', ln))
            elif ln.startswith('SLOT '):
                _, s, a, b = ln.split()
                slots.append((int(s), int(a), int(b)))
            elif ln.startswith('HTTP '):
                raise RuntimeError('fetch failed: ' + ln)
    return hdr, slots


def main():
    files = sorted(glob.glob(os.path.join(OUT, '*.out.txt')))
    data = {}
    for p in files:
        tag = os.path.basename(p)[:-len('.out.txt')]
        hdr, slots = parse_out(p)
        data[tag] = (hdr, slots)

    print('== 1. 多核不变性（同输入、不同 bn，SLOT 必须逐字节相同）==')
    groups = defaultdict(list)
    for tag in data:
        g = re.sub(r'_bn\d+$', '', tag)
        groups[g].append(tag)
    allok = True
    for g, tags in sorted(groups.items()):
        tags.sort(key=lambda t: int(t.rsplit('bn', 1)[1]))
        base = data[tags[0]][1]
        diffs = []
        for t in tags[1:]:
            cur = data[t][1]
            if cur != base:
                nd = sum(1 for x, y in zip(base, cur) if x != y)
                diffs.append('%s: %d/%d 槽不同' % (t, nd, len(base)))
            if len(cur) != len(base):
                diffs.append('%s: 槽数 %d != %d' % (t, len(cur), len(base)))
        status = 'SAME' if not diffs else 'DIFF'
        if diffs:
            allok = False
        print('  %-10s bn=%-16s %s  E=%d  %s'
              % (g, ','.join(t.rsplit('bn', 1)[1] for t in tags), status, len(base), '; '.join(diffs)))
    print('  => %s' % ('ALL BN-INVARIANT' if allok else '!!! 有 bn 依赖 !!!'))

    print()
    print('== 2. 逐案槽位统计（prefill=7777 表示 kernel 一个字节都没写）==')
    print('  %-12s %4s %4s %4s %4s %4s %4s %4s' % ('case', 'E', 'writ', 'r0=q', 'r1=-1', 'r0=-1', 'r0=-3', '7777'))
    for tag in sorted(data, key=lambda t: (re.sub(r'_bn\d+$', '', t), int(t.rsplit('bn', 1)[1]))):
        hdr, slots = data[tag]
        k = int(hdr['k'])
        E = len(slots)
        nw = sum(1 for s, a, b in slots if a != 7777 or b != 7777)
        r0q = sum(1 for s, a, b in slots if a == s // k)
        r1m1 = sum(1 for s, a, b in slots if b == -1)
        r0m1 = sum(1 for s, a, b in slots if a == -1)
        r0m3 = sum(1 for s, a, b in slots if a == -3)
        p7 = sum(1 for s, a, b in slots if a == 7777)
        print('  %-12s %4d %4d %4d %4d %4d %4d %4d' % (tag, E, nw, r0q, r1m1, r0m1, r0m3, p7))


if __name__ == '__main__':
    main()
