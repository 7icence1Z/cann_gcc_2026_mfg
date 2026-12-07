# -*- coding: utf-8 -*-
"""Is the rank-17 leaderboard row ours, and what is our true best?

The ranking lists 148 submissions, best-per-user. Our own submissions are
readable via GET /api/submissions/<sid>; anyone else's returns 403
("无权查看他人的提交记录"). That 403/200 split is therefore an ownership
oracle: fetching a candidate sid tells us whether that row is our account.

Zero shots, read-only.

Usage: python -B build/_whoami.py
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\cann_gcc_2026_mfg\tools')
import cannjudge as cj

PID = '6af1ca066bd0f9be379a6c84'

# Rank-17 row from build/ranking_1204.tsv plus our own two best-known sids.
CANDIDATES = [
    ('rank17 spot_1Z 38.91', '6b0fd26a85ad43bbe02bc0ab'),
    ('rank16 JustGoal 39.49', '6b12740685ad43bbe0844f6e'),
    ('ours v2479', '6b12b7a785ad43bbe076f23d'),
]


def main():
    print('--- ownership oracle (200 = ours, 403 = someone else) ---')
    for tag, sid in CANDIDATES:
        try:
            dd = cj.request('GET', '/api/submissions/%s' % sid)
            if isinstance(dd, dict) and 'data' in dd:
                dd = dd['data']
            res = dd.get('result') or []
            t = [round(float(c.get('time') or 0), 3) for c in res]
            print('%-24s 200  OURS      user=%r  us=%s' % (
                tag, dd.get('user'), t))
        except Exception as e:
            print('%-24s 403  not ours  (%s)' % (tag, str(e)[:48]))

    print()
    print('--- every ranking row that is ours ---')
    rows = []
    page = 1
    while True:
        r = cj.request('GET', '/api/problems/%s/ranking?page=%d&size=100'
                       % (PID, page))
        if isinstance(r, dict) and 'data' in r:
            r = r['data']
        rows.extend(r.get('rows') or [])
        if page >= int(r.get('pages') or 1):
            break
        page += 1
    mine = []
    for row in rows:
        sid = row.get('submission_id')
        try:
            dd = cj.request('GET', '/api/submissions/%s' % sid)
            mine.append(row)
        except Exception:
            pass
    mine.sort(key=lambda x: -float(x.get('score') or 0))
    print('rows we own: %d' % len(mine))
    for row in mine[:10]:
        res = row.get('result') or []
        t = [round(float(c.get('time') or 0), 3) for c in res]
        print('  score %6.2f  rank %-4s sid %s  %s' % (
            float(row.get('score') or 0), row.get('rank'),
            row.get('submission_id'), t))


main()
