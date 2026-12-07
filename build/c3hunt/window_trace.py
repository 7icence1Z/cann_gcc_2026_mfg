# -*- coding: utf-8 -*-
"""c3hunt: dump judge receipts (READ ONLY) for a set of shots so that c3 can be
compared inside the SAME window (the only valid comparison).

Usage:
  python -X utf8 -B build/c3hunt/window_trace.py --from 2026-12-04T20:00 --to 2026-12-05T21:00
  python -X utf8 -B build/c3hunt/window_trace.py --sid 6b132dd785ad43bbe0246fc4 [--sid ...]

Reads build/shots_pending.tsv (frozen; opened read-only) for the shot -> sid map.
Never fires, never writes anything except stdout.
"""
import sys, os, time, json

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import cannjudge as cj


def load_shots():
    rows = []
    with open(os.path.join(ROOT, 'build', 'shots_pending.tsv'), 'r',
              encoding='utf-8', newline='') as f:
        for line in f:
            parts = line.rstrip('\n').split('\t')
            if len(parts) < 4 or not parts[1]:
                continue
            rows.append((parts[0], parts[1], parts[3]))
    return rows


def receipt(sid):
    d = cj.request('GET', '/api/submissions/%s' % sid)
    if isinstance(d, dict) and 'data' in d:
        d = d['data']
    return d


def main():
    a = sys.argv[1:]
    sids = []
    if '--sid' in a:
        sids = [(None, a[i + 1], None) for i, x in enumerate(a) if x == '--sid']
    else:
        lo = a[a.index('--from') + 1] if '--from' in a else '0000'
        hi = a[a.index('--to') + 1] if '--to' in a else '9999'
        for name, sid, ts in load_shots():
            if lo <= ts[:16] <= hi:
                sids.append((name, sid, ts))
    print('%d shots' % len(sids))
    hdr = '%-22s %-17s %-19s' % ('name', 'create', 'status')
    for i in range(8):
        hdr += ' %8s' % ('c%d' % (i + 1))
    print(hdr)
    for name, sid, ts in sids:
        try:
            d = receipt(sid)
        except SystemExit as e:
            print('%-22s %s FETCH-FAIL %s' % (name, sid, e))
            continue
        res = d.get('result') or []
        by = {}
        for it in res:
            by[it.get('testcase_id')] = it
        # order by best_time fingerprint: c1..c8 come back in fixed testcase order
        line = '%-22s %-17s %-19s' % (name, d.get('create_time', '')[5:16], d.get('status'))
        times = []
        for it in res:
            t = it.get('time')
            times.append(t)
            line += ' %8.3f' % (t if t is not None else -1)
        sc = 0.0
        for i, it in enumerate(res):
            bt = it.get('best_time')
            tt = it.get('time')
            if bt and tt:
                import math
                sc += 100.0 / (1.0 + math.log(tt / bt) / math.log(1.5))
        sc /= max(1, len(res))
        print(line, '  avg=%.2f' % sc)
        sys.stdout.flush()


main()
