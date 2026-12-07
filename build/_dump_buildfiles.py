# -*- coding: utf-8 -*-
"""Dump the platform-side build files from a judge receipt.

The receipt carries a `files` list (the full submission bundle as the judge sees
it, including the platform-supplied CMakeLists.txt). This prints every path and
the verbatim content of the build-system files, so we can reverse-engineer the
compile command / flags the judge actually uses.

Usage: python -B build/_dump_buildfiles.py <sid>
"""
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\cann_gcc_2026_mfg\tools')
import cannjudge as cj


def main():
    sid = sys.argv[1]
    dd = cj.request('GET', '/api/submissions/%s' % sid)
    if isinstance(dd, dict) and 'data' in dd:
        dd = dd['data']
    files = dd.get('files') or []
    print('total files in receipt = %d' % len(files))
    print()
    print('%-46s %10s' % ('path', 'chars'))
    print('-' * 60)
    for f in files:
        p = f.get('path') or f.get('key') or '?'
        c = f.get('content') or ''
        print('%-46s %10d' % (p, len(c)))
    print()
    print('=' * 78)
    print('BUILD-SYSTEM FILE CONTENTS (verbatim)')
    print('=' * 78)
    want = ('.txt', '.cmake', '.json', '.sh', '.py', '.cfg', '.ini', '.mk')
    for f in files:
        p = f.get('path') or ''
        c = f.get('content') or ''
        if p.lower().endswith(want):
            print()
            print('#' * 78)
            print('# FILE: %s   (%d chars)' % (p, len(c)))
            print('#' * 78)
            sys.stdout.write(c)
            if not c.endswith('\n'):
                print()
    # also: does the receipt carry the problem's testcase list anywhere?
    print()
    print('=' * 78)
    print('TESTCASE / PROBLEM METADATA')
    print('=' * 78)
    for k in ('total_testcase_count', 'theory_score', 'status', 'valid',
              'judge_revision', 'problem_id'):
        print('  %-24s %r' % (k, dd.get(k)))
    print('  %-24s %r' % ('problem keys', sorted((dd.get('problem') or {}).keys())))
    print('  %-24s %r' % ('problem', dd.get('problem')))
    print('  %-24s %d' % ('len(result)', len(dd.get('result') or [])))


main()
