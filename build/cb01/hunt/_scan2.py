import json, io, os, re
base = r"D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL"
outdir = r"D:\cann_gcc_2026_mfg\build\cb01\hunt\_radius"
os.makedirs(outdir, exist_ok=True)

kw = re.compile(r'radius|ball_query|ballquery', re.I)
seen = {}
n = 0
with io.open(os.path.join(base, "code_cann.jsonl"), encoding='utf-8', errors='replace') as f:
    for line in f:
        if not line.strip(): continue
        n += 1
        if not kw.search(line[:4000]):
            continue
        d = json.loads(line)
        p = d.get('path') or ''
        if not kw.search(p):
            continue
        seen.setdefault(p, []).append(d)

log = ["code_cann lines=%d  radius-path entries=%d" % (n, len(seen))]
for p in sorted(seen):
    d = seen[p][0]
    log.append("%-110s bytes=%-7s lines=%-6s cat=%s" % (p, d.get('bytes'), d.get('lines'), d.get('category')))
io.open(os.path.join(outdir, "_paths.txt"), 'w', encoding='utf-8', newline='\n').write("\n".join(log))

# dump contents of the interesting ones (dedupe by content hash)
import hashlib
done = {}
for p in sorted(seen):
    for d in seen[p]:
        c = d.get('content') or ''
        h = hashlib.sha1(c.encode('utf-8', 'replace')).hexdigest()[:10]
        if h in done: continue
        done[h] = p
        safe = re.sub(r'[^0-9A-Za-z_.\u4e00-\u9fff+-]', '_', p)[-150:]
        fn = os.path.join(outdir, h + "__" + safe)
        io.open(fn, 'w', encoding='utf-8', newline='\n').write(c)
print("dumped", len(done), "unique files")
