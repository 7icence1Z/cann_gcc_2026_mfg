# -*- coding: utf-8 -*-
"""Fetch live /api/submissions/<sid> for every sid in build/shotlog.tsv.

Read-only platform calls (no submissions, no quota).  Output:
  build/research/mining/live_shots.json          -- per-cell time_us + tbest + md5 of the 4 uploaded files
  build/research/mining/submitted/<md5>.cpp      -- deduped kernel source exactly as submitted

The md5s let us group shots by *byte identity of what was uploaded*, which is the only
sound anchor for "same-bytes refire" noise.

Run:  python -X utf8 -B build\research\mining\fetch_live.py [--refresh]
"""
import hashlib, json, os, sys, time

ROOT = r'D:\cann_gcc_2026_mfg'
OUT = os.path.join(ROOT, 'build', 'research', 'mining', 'live_shots.json')
SUB = os.path.join(ROOT, 'build', 'research', 'mining', 'submitted')
KEYS = ('kernel_cpp', 'host_cpp', 'tiling_h', 'tiling_key_h')


def ledger():
    p = os.path.join(ROOT, 'build', 'shotlog.tsv')
    rows = []
    for l in open(p, encoding='utf-8'):
        if l.startswith('#') or not l.strip():
            continue
        f = l.rstrip('\n').split('\t')
        rows.append(dict(idx=len(rows) + 1, ts=f[0], variant=f[1], sid=f[2], raw=f))
    return rows


def main():
    refresh = '--refresh' in sys.argv
    os.makedirs(SUB, exist_ok=True)
    rows = ledger()
    have = {}
    if os.path.exists(OUT) and not refresh:
        have = json.load(open(OUT, encoding='utf-8'))
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import cannjudge as cj
    n_new = 0
    for r in rows:
        sid = r['sid']
        if sid in have and have[sid].get('ok') and 'md5' in have[sid]:
            continue
        try:
            dd = cj.request('GET', '/api/submissions/%s' % sid)
            dd = dd.get('data', dd)
            res = dd.get('result') or []
            files = {}
            for k in KEYS:
                body = dd.get(k) or ''
                if body and k == 'kernel_cpp':
                    h = hashlib.md5(body.encode('utf-8')).hexdigest()
                    fp = os.path.join(SUB, h + '.cpp')
                    if not os.path.exists(fp):
                        open(fp, 'w', encoding='utf-8', newline='').write(body)
                    files[k] = h
                else:
                    files[k] = hashlib.md5(body.encode('utf-8')).hexdigest() if body else ''
            files['lens'] = {k: len(str(dd.get(k) or '')) for k in KEYS}
            have[sid] = dict(
                ok=True, status=dd.get('status'), create_time=dd.get('create_time'),
                judge_revision=dd.get('judge_revision'), files=files,
                cases=[dict(testcase_id=it.get('testcase_id'),
                            t=it.get('time'), tbest=it.get('best_time'),
                            prec=it.get('precision_ratio'),
                            status=it.get('testcase_status'),
                            score=it.get('score')) for it in res],
                fetched=time.strftime('%Y-%m-%dT%H:%M:%S'))
            n_new += 1
            print('%3d %-40s %-14s k=%s %s' % (
                r['idx'], sid, have[sid]['status'], files['kernel_cpp'][:8],
                ' '.join('%.1f' % (c['t'] or 0) for c in have[sid]['cases'])))
        except Exception as e:
            have[sid] = dict(ok=False, err='%s: %s' % (type(e).__name__, e))
            print('%3d %-40s FAIL %s' % (r['idx'], sid, have[sid]['err']))
    json.dump(have, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('\nwrote %s  (%d entries, %d newly fetched)' % (OUT, len(have), n_new))


if __name__ == '__main__':
    main()
