# -*- coding: utf-8 -*-
"""Read the platform ranking for 04 Radius: our real score and our neighbours.

This is the authoritative score source -- we have been scoring ourselves with a
reconstructed ln formula because the submission receipt carries no score field.

Usage: python -B build/_read_ranking.py [limit]
"""
import json
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\cann_gcc_2026_mfg\tools')
import cannjudge as cj

LIMIT = int(sys.argv[1]) if len(sys.argv) > 1 else 30


def walk(obj, path=''):
    """Print every scalar leaf with its path, so nothing hides in nesting."""
    out = []
    if isinstance(obj, dict):
        for k in obj:
            out.extend(walk(obj[k], path + '/' + str(k)))
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:40]):
            out.extend(walk(v, path + '[%d]' % i))
    else:
        out.append((path, obj))
    return out


def main():
    pid = cj.problem_id('radius')
    print('pid = %s' % pid)
    r = cj.request('GET', '/api/problems/%s/ranking' % pid, payload=None)
    if isinstance(r, dict) and 'data' in r:
        r = r['data']
    print('type = %s' % type(r).__name__)
    print()
    # figure out the row list
    rows = r
    if isinstance(r, dict):
        print('top-level keys: %s' % sorted(r.keys()))
        for k in r:
            if isinstance(r[k], list) and r[k] and isinstance(r[k][0], dict):
                rows = r[k]
                print('rows source = %r  (n=%d)' % (k, len(r[k])))
                break
    if not isinstance(rows, list) or not rows:
        print()
        print('RAW:')
        print(json.dumps(r, ensure_ascii=False, indent=1)[:4000])
        return
    print()
    print('row keys: %s' % sorted(rows[0].keys()))
    print()
    leaves = walk(rows[0])
    print('first-row leaves:')
    for p, v in leaves:
        print('   %-40s %r' % (p, v))
    print()
    print('=' * 100)
    print('ALL ROWS (first %d)' % min(LIMIT, len(rows)))
    print('=' * 100)
    for i, it in enumerate(rows[:LIMIT], 1):
        bits = []
        for k in sorted(it.keys()):
            v = it[k]
            if isinstance(v, (dict, list)):
                continue
            bits.append('%s=%s' % (k, v))
        print('%3d. %s' % (i, '  '.join(bits)))


main()
