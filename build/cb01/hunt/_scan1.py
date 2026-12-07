import json, io, os, re
base = r"D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL"
outdir = r"D:\cann_gcc_2026_mfg\build\cb01\hunt\_idx"
os.makedirs(outdir, exist_ok=True)
W = lambda n, s: io.open(os.path.join(outdir, n), 'w', encoding='utf-8', newline='\n').write(s)

# ---- 1. index.jsonl : find radius-related entries
p = os.path.join(base, "index.jsonl")
kw = re.compile(r'radius|ball|knn|nearest|point.?cloud|点云|邻域|poisson|chamfer', re.I)
hits = []
paths = {}
with io.open(p, encoding='utf-8', errors='replace') as f:
    for line in f:
        if not line.strip(): continue
        d = json.loads(line)
        pth = d.get('path') or ''
        op = d.get('operator') or ''
        paths[pth] = paths.get(pth, 0) + 1
        if kw.search(pth) or kw.search(op) or kw.search(d.get('file') or ''):
            hits.append(d)
buf = []
buf.append("index.jsonl total paths=%d hits=%d\n" % (len(paths), len(hits)))
for d in hits:
    buf.append("path=%s | file=%s | op=%s | bytes=%s | lines=%s | cat=%s | team=%s | season=%s" % (
        d.get('path'), d.get('file'), d.get('operator'), d.get('bytes'), d.get('lines'),
        d.get('category'), d.get('team'), d.get('season')))
W("index_radius_hits.txt", "\n".join(buf))

# also dump all distinct top-level dirs of paths
tops = {}
for pth in paths:
    t = pth.split('\\')[0] if '\\' in pth else pth.split('/')[0]
    tops[t] = tops.get(t, 0) + 1
W("index_tops.txt", "\n".join("%6d  %s" % (v, k) for k, v in sorted(tops.items(), key=lambda x: -x[1])))
print("done")
