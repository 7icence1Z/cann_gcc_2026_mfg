# -*- coding: utf-8 -*-
"""Dump the FULL raw judge receipt for one sid: every top-level key and every
per-testcase key, with types and values. Nothing is filtered.

Usage: python -B build/_dump_shot_raw.py <sid>
"""
import json
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\cann_gcc_2026_mfg\tools')
import cannjudge as cj


def show(label, v):
    t = type(v).__name__
    s = repr(v)
    if len(s) > 300:
        s = s[:300] + '...<%d chars>' % len(repr(v))
    print('  %-24s [%-10s] %s' % (label, t, s))


def main():
    sid = sys.argv[1]
    dd = cj.request('GET', '/api/submissions/%s' % sid)
    if isinstance(dd, dict) and 'data' in dd:
        dd = dd['data']
    print('=' * 78)
    print('TOP LEVEL KEYS  (%d)' % len(dd))
    print('=' * 78)
    for k in sorted(dd.keys()):
        v = dd[k]
        if k == 'result':
            print('  %-24s [%-10s] len=%d' % (k, type(v).__name__, len(v)))
        elif isinstance(v, str) and len(v) > 120:
            print('  %-24s [str       ] len=%d  head=%r' % (k, len(v), v[:80]))
        else:
            show(k, v)
    res = dd.get('result') or []
    for i, it in enumerate(res, 1):
        print()
        print('-' * 78)
        print('result[%d]  keys=%s' % (i, sorted(it.keys())))
        print('-' * 78)
        for k in sorted(it.keys()):
            show(k, it[k])
    # cross-case aggregates: which keys are constant, which vary
    if res:
        print()
        print('=' * 78)
        print('PER-KEY SUMMARY ACROSS ALL %d CASES' % len(res))
        print('=' * 78)
        keys = sorted({k for it in res for k in it.keys()})
        for k in keys:
            vals = [it.get(k) for it in res]
            uniq = []
            for v in vals:
                if v not in uniq:
                    uniq.append(v)
            print('  %-20s distinct=%d  values=%s' % (k, len(uniq), uniq[:8]))


main()
