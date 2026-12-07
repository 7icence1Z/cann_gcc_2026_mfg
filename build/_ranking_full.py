# -*- coding: utf-8 -*-
"""Full ranking dump for 04 Radius.

Pulls every page of /api/problems/<pid>/ranking, prints each submission's
per-testcase times, recomputes the score with the ln law to prove the formula,
and cross-references our own team so we know our true rank and score.

Usage: python -B build/_ranking_full.py [out.tsv]
"""
import json
import math
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\cann_gcc_2026_mfg\tools')
import cannjudge as cj

LN15 = math.log(1.5)


def score_of(times, tbest):
    tot, n = 0.0, 0
    for t, tb in zip(times, tbest):
        if t > 0 and tb > 0:
            tot += 100.0 / (1.0 + math.log(t / tb) / LN15)
            n += 1
    return (tot / n if n else 0.0), n


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else None
    pid = cj.problem_id('radius')
    allrows, seen = [], set()
    page = 1
    meta = {}
    while page <= 40:
        r = cj.request('GET', '/api/problems/%s/ranking?page=%d&size=100' % (pid, page))
        if isinstance(r, dict) and 'data' in r:
            r = r['data']
        if not isinstance(r, dict):
            break
        rows = r.get('rows') or []
        if not meta:
            meta = {k: r.get(k) for k in ('total', 'size', 'pages', 'current',
                                          'total_testcase_count')}
            print('META: %r' % meta)
            tc = r.get('testcases')
            if tc:
                print('TESTCASES (%d):' % len(tc))
                print(json.dumps(tc, ensure_ascii=False)[:3000])
            print()
        new = 0
        for it in rows:
            sid = it.get('submission_id')
            if sid in seen:
                continue
            seen.add(sid)
            allrows.append(it)
            new += 1
        if new == 0:
            break
        page += 1
    print('collected %d submissions from %d pages' % (len(allrows), page - 1))
    if not allrows:
        return

    # tbest = per-testcase minimum across the whole leaderboard
    ncase = max(len(it.get('result') or []) for it in allrows)
    tbest = [0.0] * ncase
    for it in allrows:
        for i, c in enumerate(it.get('result') or []):
            t = float(c.get('time') or 0.0)
            if t > 0 and (tbest[i] == 0.0 or t < tbest[i]):
                tbest[i] = t
    print('derived tbest (leaderboard minimum): %s' % [round(x, 3) for x in tbest])

    # cross-check: does our formula reproduce the platform score?
    print()
    print('%-4s %-9s %-22s %7s %7s  %s' % ('rk', 'score', 'nickname', 'recalc', 'delta', 'sid'))
    print('-' * 96)
    worst = 0.0
    for it in allrows:
        times = [float(c.get('time') or 0.0) for c in (it.get('result') or [])]
        s, _ = score_of(times, tbest)
        d = s - float(it.get('score') or 0.0)
        worst = max(worst, abs(d))
        print('%-4s %-9s %-22s %7.2f %+7.3f  %s' % (
            it.get('rank'), it.get('score'),
            ((it.get('user') or {}).get('nickname') or '?')[:22],
            s, d, it.get('submission_id')))
    print()
    print('MAX |recalc - platform| = %.4f  (formula + leaderboard-min tbest is %s)'
          % (worst, 'CONFIRMED' if worst < 0.05 else 'NOT the model'))

    if out:
        with open(out, 'w', encoding='utf-8', newline='\n') as f:
            f.write('rank\tscore\tnickname\tsid\tcreate_time\t' +
                    '\t'.join('c%d' % (i + 1) for i in range(ncase)) + '\n')
            for it in allrows:
                times = [float(c.get('time') or 0.0) for c in (it.get('result') or [])]
                f.write('%s\t%s\t%s\t%s\t%s\t%s\n' % (
                    it.get('rank'), it.get('score'),
                    ((it.get('user') or {}).get('nickname') or '?'),
                    it.get('submission_id'), it.get('create_time'),
                    '\t'.join('%.3f' % t for t in times)))
        print('wrote %s' % out)


main()
