# -*- coding: utf-8 -*-
"""Extract entries from refs JSONL datasets by path substring (single pass per file)."""
import json, glob, os, sys, io, time

_c = glob.glob('refs/*_JSONL*/*/index.jsonl')
ROOT = os.path.dirname(_c[0])
CODE_FILES = ('code_elec.jsonl', 'code_cann.jsonl', 'docs_analysis.jsonl',
              'code_skill.jsonl', 'code_s5s6_2024.jsonl')


def load_index(pat):
    hits = {}
    with open(os.path.join(ROOT, 'index.jsonl'), encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            p = str(row.get('path') or '')
            if pat.lower() in p.lower():
                hits[row.get('id')] = row
    return hits


def dump(pat, outdir, maxbytes=6_000_000):
    t0 = time.time()
    hits = load_index(pat)
    print('pattern %r -> %d index hits' % (pat, len(hits)))
    os.makedirs(outdir, exist_ok=True)
    got = {}
    for fn in CODE_FILES:
        fp = os.path.join(ROOT, fn)
        if not os.path.exists(fp):
            continue
        n = 0
        with open(fp, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                d = json.loads(line)
                rid = d.get('id')
                if rid in hits and rid not in got:
                    got[rid] = d.get('content')
                    n += 1
        print('  scanned %-24s +%d' % (fn, n))
        if len(got) == len(hits):
            break
    written = []
    for rid, row in hits.items():
        p = str(row['path']).replace('\\', '/')
        name = p.split('/')[-1]
        parent = p.split('/')[-2] if '/' in p else 'root'
        dst = os.path.join(outdir, parent + '__' + name)
        content = got.get(rid)
        if content is None:
            print('  MISSING:', p)
            continue
        if len(content) > maxbytes:
            content = content[:maxbytes] + '\n/* TRUNCATED */\n'
        with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
            f.write(content)
        written.append((dst, len(content), row.get('lines')))
    for w in sorted(written, key=lambda x: -x[1]):
        print('  %-90s %8d B  %6s L' % w)
    print('done in %.1fs' % (time.time() - t0))
    return written


if __name__ == '__main__':
    pat = sys.argv[1]
    outdir = sys.argv[2] if len(sys.argv) > 2 else 'build/v1920_refs_distill/raw'
    dump(pat, outdir)
