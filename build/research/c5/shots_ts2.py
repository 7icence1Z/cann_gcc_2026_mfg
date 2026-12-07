# -*- coding: utf-8 -*-
"""宽松版：列出某天所有能读到 c4/c5/c6 时间的炮（不管其它格状态）。"""
import json
import sys

PATH = 'build/shots_cache.json'


def main():
    day = sys.argv[1] if len(sys.argv) > 1 else '2026-11-20'
    d = json.load(open(PATH, encoding='utf-8'))
    rows = []
    for sid, v in d.items():
        note = v.get('note', '')
        ts = note.split('\t')[0] if '\t' in note else ''
        rows.append((ts, v.get('variant', ''), sid, v))
    rows.sort()
    print('time                 variant                  ' + ' '.join(
        'c%d' % i for i in range(1, 9)))
    for ts, var, sid, v in rows:
        if not ts.startswith(day):
            continue
        c = v.get('cases', [])
        if len(c) < 8:
            continue
        if c[3].get('time_us') is None and c[4].get('time_us') is None:
            continue
        cells = ''.join(('%9.1f' % x['time_us']) if x.get('time_us') is not None
                        else '        -' for x in c)
        print('%-20s %-24s %s' % (ts, var, cells))


if __name__ == '__main__':
    main()
