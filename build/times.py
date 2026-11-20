import re, io, sys, json
sys.path.insert(0, 'tools')
import cannjudge
txt = io.open('ops/radius/SHOTS.md', encoding='utf-8').read()
pairs = re.findall(r'ops/radius/([A-Za-z0-9_\-\u4e00-\u9fff]+)`.*?submissionId": "([0-9a-f]{24})', txt)
pairs.append(('v154-twobitprobe', '6afbbc9d6bd0f9be37977015'))
seen = set()
print(f"{'variant':26s} {'sid':26s} {'c1_us':>10s} {'c1_p':>10s} {'c2_us':>10s} {'c2_p':>10s}")
for name, sid in pairs:
    if sid in seen: continue
    seen.add(sid)
    try:
        r = cannjudge.request('GET', '/api/submissions/' + sid)
    except Exception as e:
        print(name, sid, 'ERR', e); continue
    res = r.get('result') or []
    def cell(i, key):
        if i < len(res):
            v = res[i].get(key)
            return v
        return None
    c1t, c1p = cell(0,'time'), cell(0,'precision_ratio')
    c2t, c2p = cell(1,'time'), cell(1,'precision_ratio')
    def f(x):
        return '-' if x is None else (f"{x:.3f}" if isinstance(x,(int,float)) else str(x))
    print(f"{name:26s} {sid:26s} {f(c1t):>10s} {f(c1p):>10s} {f(c2t):>10s} {f(c2p):>10s}")
