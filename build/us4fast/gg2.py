import os, re
root = '/usr/local/Ascend'
hits = 0
for dp, dn, fn in os.walk(root):
    if '/include' not in dp and not dp.endswith('include'):
        continue
    for f in fn:
        if not f.endswith(('.h', '.hpp')):
            continue
        p = os.path.join(dp, f)
        try:
            t = open(p, encoding='utf-8', errors='replace').read()
        except Exception:
            continue
        if 'GetTilingData' not in t:
            continue
        L = t.split('\n')
        for i, l in enumerate(L):
            if 'GetTilingData' in l:
                print('==', p, i + 1)
                for k in range(max(0, i - 2), min(len(L), i + 30)):
                    print('   ', L[k].rstrip()[:170])
                hits += 1
                if hits > 1:
                    raise SystemExit
print('hits', hits)
