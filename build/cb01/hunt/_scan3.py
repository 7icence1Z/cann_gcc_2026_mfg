import json, io, os, re
base = r"D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL"
outdir = r"D:\cann_gcc_2026_mfg\build\cb01\hunt\_idx"
W = lambda n, s: io.open(os.path.join(outdir, n), 'w', encoding='utf-8', newline='\n').write(s)
kw = re.compile(r'点云|制造|radius|mfg|gcc_2026|ball', re.I)
paths = set()
with io.open(os.path.join(base, "index.jsonl"), encoding='utf-8', errors='replace') as f:
    for line in f:
        d = json.loads(line)
        paths.add(d.get('path') or '')
sel = sorted(p for p in paths if kw.search(p))
W("index_pt_cloud.txt", "\n".join(sel))
print(len(paths), len(sel))
