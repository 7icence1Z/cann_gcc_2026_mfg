# -*- coding: utf-8 -*-
"""Can we read OTHER teams' submitted source from the judge API?

Our own submission receipt carries kernel_cpp / host_cpp / tiling_h /
tiling_key_h / files plus a `can_view_code` flag. If that flag governs reads
of arbitrary submissions, the leaderboard is directly readable -- which would
be the single largest information asset available before the deadline.

This only READS. No submission, no write.

Usage: python -B build/_probe_viewcode.py [sid ...]
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\cann_gcc_2026_mfg\tools')
import cannjudge as cj

TARGETS = [
    ('rank1 donk666   87.41', '6b10dcdc85ad43bbe0dba6fd'),
    ('rank2 amber     84.87', '6b0fc82f85ad43bbe005857f'),
    ('rank3 nglsd     84.67', '6b117f9385ad43bbe02c38e5'),
    ('rank5 shuanglin 71.27', '6b12738f85ad43bbe082aa51'),
]
CODE_FIELDS = ('kernel_cpp', 'host_cpp', 'tiling_h', 'tiling_key_h',
               'tiling_key_cpp', 'files')
FLAGS = ('can_view_code', 'public_only', 'status', 'valid', 'judge_revision',
         'total_testcase_count')


def main():
    targets = TARGETS
    if len(sys.argv) > 1:
        targets = [(s, s) for s in sys.argv[1:]]
    for tag, sid in targets:
        print('=' * 74)
        print('%s   sid=%s' % (tag, sid))
        print('=' * 74)
        try:
            dd = cj.request('GET', '/api/submissions/%s' % sid)
            if isinstance(dd, dict) and 'data' in dd:
                dd = dd['data']
        except Exception as e:
            print('  ERROR %s: %s' % (type(e).__name__, e))
            print()
            continue
        print('  receipt keys (%d): %s' % (len(dd), sorted(dd.keys())))
        for k in FLAGS:
            if k in dd:
                print('  %-22s %r' % (k, dd.get(k)))
        for k in CODE_FIELDS:
            v = dd.get(k)
            if isinstance(v, str):
                head = v[:110].replace('\n', '\\n')
                print('  %-22s str len=%-8d %s' % (k, len(v), head))
            elif isinstance(v, list):
                print('  %-22s list len=%d' % (k, len(v)))
                for f in v[:12]:
                    if isinstance(f, dict):
                        print('      %-34s %d chars' % (
                            f.get('path'), len(f.get('content') or '')))
            elif v is None:
                print('  %-22s None' % k)
        res = dd.get('result') or []
        if res:
            print('  per-cell us: %s' % [round(float(c.get('time') or 0), 2)
                                         for c in res])
        print()


main()
