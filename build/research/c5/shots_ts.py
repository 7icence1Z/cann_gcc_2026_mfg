# -*- coding: utf-8 -*-
"""c5 研究：从 build/shots_cache.json 重建 8 格逐炮时间序列（只读，不改既有文件）。
用法: python -B build/research/c5/shots_ts.py [日期前缀 如 2026-11-20] [过滤包名子串]
"""
import json
import sys

PATH = 'build/shots_cache.json'


def main():
    day = sys.argv[1] if len(sys.argv) > 1 else '2026-11-20'
    pat = sys.argv[2] if len(sys.argv) > 2 else ''
    d = json.load(open(PATH, encoding='utf-8'))
    rows = []
    for sid, v in d.items():
        note = v.get('note', '')
        ts = note.split('\t')[0] if '\t' in note else ''
        rows.append((ts, v.get('variant', ''), sid, v))
    rows.sort()
    hdr = 'time                 variant                  ' + ' '.join(
        'c%d' % i for i in range(1, 9)) + '  status'
    print(hdr)
    for ts, var, sid, v in rows:
        if not ts.startswith(day):
            continue
        if pat and pat not in var:
            continue
        c = v.get('cases', [])
        if len(c) < 8:
            continue
        if any(x.get('time_us') is None for x in c):
            continue
        if any(x.get('status') != 'Pass' for x in c):
            continue
        cells = ''.join('%9.1f' % x['time_us'] for x in c)
        print('%-20s %-24s %s  %s' % (ts, var, cells, v.get('status')))


if __name__ == '__main__':
    main()
