# -*- coding: utf-8 -*-
"""read-only scan of refs/算子库_JSONL数据集 for timing evidence.
usage: python -B build/refdistill_scan.py <mode>
modes: keys | kw <regex> | us
"""
import io
import json
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    '..', 'refs', '算子库_JSONL数据集', '算子库_JSONL')
FILES = ['index.jsonl', 'docs_analysis.jsonl', 'code_elec.jsonl',
         'code_skill.jsonl', 'code_s5s6_2024.jsonl', 'code_cann.jsonl']


def iter_records(fn, maxbytes=None):
    p = os.path.join(ROOT, fn)
    with io.open(p, 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except Exception:
                continue


def mode_keys():
    for fn in FILES:
        keys = {}
        n = 0
        for r in iter_records(fn):
            n += 1
            for k in r:
                keys.setdefault(k, type(r[k]).__name__)
        print('%-22s n=%-6d keys=%s' % (fn, n, sorted(keys.items())))


def mode_kw(pat, fn=None):
    rx = re.compile(pat)
    files = [fn] if fn else FILES
    hits = 0
    for f in files:
        for r in iter_records(f):
            blob = json.dumps(r, ensure_ascii=False)
            if rx.search(blob):
                hits += 1
                print('--- %s | %s | %s | %s' % (f, r.get('season'), r.get('path'),
                                                 (r.get('summary') or '')[:120]))
                if hits > 200:
                    print('... truncated')
                    return
    print('total hits', hits)


def mode_us():
    """find µs-scale numbers together with 启动/空核/开销 wording."""
    rx_num = re.compile(r'(\d+(?:\.\d+)?)\s*(?:µs|us|微秒)')
    rx_word = re.compile(r'空核|进核|启动|发射|开销|overhead|launch|entry|floor|头开销')
    for f in FILES:
        for r in iter_records(f):
            content = r.get('content') or ''
            if not content:
                continue
            if not rx_word.search(content):
                continue
            for i, line in enumerate(content.split('\n'), 1):
                if rx_word.search(line) and rx_num.search(line):
                    print('%s\t%s:%d\t%s' % (r.get('path'), f, i, line.strip()[:300]))


def all_files():
    return [f for f in FILES if os.path.exists(os.path.join(ROOT, f))
            and f != 'index.jsonl']


def mode_g(pat, pathsub=None, limit=400):
    """grep content lines across the dataset (source code + docs)."""
    rx = re.compile(pat)
    n = 0
    for f in all_files():
        for r in iter_records(f):
            path = r.get('path') or ''
            if pathsub and pathsub.lower() not in path.lower():
                continue
            content = r.get('content') or ''
            if not content:
                continue
            for i, line in enumerate(content.split('\n'), 1):
                if rx.search(line):
                    n += 1
                    print('%s :: %s:%d :: %s' % (f, path, i, line.strip()[:400]))
                    if n >= limit:
                        print('... truncated at', limit)
                        return
    print('total', n)


def mode_doc(pathsub, lo=1, hi=2030):
    """print numbered lines of the first record whose path contains pathsub."""
    for f in all_files():
        for r in iter_records(f):
            path = r.get('path') or ''
            if pathsub.lower() not in path.lower():
                continue
            content = r.get('content') or ''
            lines = content.split('\n')
            print('# %s :: %s  (%d lines)' % (f, path, len(lines)))
            for i, line in enumerate(lines[lo - 1:hi], lo):
                print('%d| %s' % (i, line))
            return
    print('not found', pathsub)


def mode_stat(pathsub='op_kernel', limit=15, minlines=20):
    """per-kernel structural census: scalar write-back vs vector write-back."""
    rows = []
    for f in all_files():
        if f == 'docs_analysis.jsonl':
            continue
        for r in iter_records(f):
            path = r.get('path') or ''
            if pathsub not in path:
                continue
            c = r.get('content') or ''
            n = c.count('\n') + 1
            if n < minlines:
                continue
            rows.append({
                'path': path,
                'lines': n,
                'bytes': r.get('bytes') or len(c),
                'setv': len(re.findall(r'\bSetValue\b', c)),
                'getv': len(re.findall(r'\bGetValue\b', c)),
                'dcpad': len(re.findall(r'\bDataCopyPad\b', c)),
                'dcopy': len(re.findall(r'\bDataCopy\s*\(', c)),
                'gmask': len(re.findall(r'\bGatherMask\b', c)),
                'gath': len(re.findall(r'\bGather\s*\(', c)),
                'sort': len(re.findall(r'\bSort\b|MrgSort', c)),
                'ws': 1 if re.search(r'GetWorkspaceSizes?\(1\)\[0\]\s*=', c) else 0,
            })
    print('== kernels scanned:', len(rows))
    nz = [r for r in rows if r['setv'] > 0 or r['getv'] > 0]
    print('== with any SetValue/GetValue: %d (%.0f%%)' % (len(nz), 100.0 * len(nz) / max(1, len(rows))))
    heavy = [r for r in rows if r['setv'] + r['getv'] >= 10]
    print('== with >=10 SetValue/GetValue: %d (%.0f%%)' % (len(heavy), 100.0 * len(heavy) / max(1, len(rows))))
    clean = [r for r in rows if r['setv'] + r['getv'] == 0 and r['dcpad'] > 0]
    print('== zero scalar write-back AND uses DataCopyPad: %d (%.0f%%)'
          % (len(clean), 100.0 * len(clean) / max(1, len(rows))))
    print()
    print('== smallest by lines (top %d):' % limit)
    for r in sorted(rows, key=lambda x: x['lines'])[:limit]:
        print('%5d L  setv=%-3d getv=%-3d dcpad=%-2d dcopy=%-2d gmask=%-2d sort=%-2d  %s'
              % (r['lines'], r['setv'], r['getv'], r['dcpad'], r['dcopy'], r['gmask'], r['sort'], r['path']))


if __name__ == '__main__':
    m = sys.argv[1] if len(sys.argv) > 1 else 'keys'
    if m == 'keys':
        mode_keys()
    elif m == 'kw':
        mode_kw(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    elif m == 'us':
        mode_us()
    elif m == 'g':
        mode_g(sys.argv[2],
               sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != '-' else None,
               int(sys.argv[4]) if len(sys.argv) > 4 else 400)
    elif m == 'doc':
        mode_doc(sys.argv[2],
                 int(sys.argv[3]) if len(sys.argv) > 3 else 1,
                 int(sys.argv[4]) if len(sys.argv) > 4 else 2030)
    elif m == 'stat':
        mode_stat(sys.argv[2] if len(sys.argv) > 2 else 'op_kernel',
                  int(sys.argv[3]) if len(sys.argv) > 3 else 15)
    else:
        print(__doc__)
