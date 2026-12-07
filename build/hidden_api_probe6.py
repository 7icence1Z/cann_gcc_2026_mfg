"""Try to read top-ranked submissions' code (READ-ONLY)."""
import sys, json
sys.path.insert(0, 'tools')
import cannjudge as c

SIDS = [
    ('rank1', '6b14e0c685ad43bbe0c48be6'),
    ('rank2', '6b117f9385ad43bbe02c38e5'),
]
for name, sid in SIDS:
    try:
        r = c.request('GET', f'/api/submissions/{sid}')
    except SystemExit as e:
        print(name, 'EXIT', str(e)[:120]); continue
    print(f'== {name} {sid} status={r.get("status")} can_view_code={r.get("can_view_code")} public_only={r.get("public_only")}')
    for k in ['kernel_cpp', 'host_cpp', 'tiling_h', 'tiling_key_cpp', 'tiling_key_h', 'files']:
        v = r.get(k)
        if isinstance(v, str):
            print(f'   {k}: str len={len(v)} head={v[:120]!r}')
        elif isinstance(v, (list, dict)):
            print(f'   {k}: {type(v).__name__} len={len(v)} {str(v)[:200]}')
        else:
            print(f'   {k}: {v!r}')
