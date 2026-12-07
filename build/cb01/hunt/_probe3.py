import json, io, os
base = r"D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL"
outdir = r"D:\cann_gcc_2026_mfg\build\cb01\hunt\_idx"
os.makedirs(outdir, exist_ok=True)

for name in ("index.jsonl", "code_skill.jsonl"):
    p = os.path.join(base, name)
    n = 0
    with io.open(p, encoding='utf-8', errors='replace') as f:
        first = None
        for line in f:
            if not line.strip():
                continue
            n += 1
            if first is None:
                first = json.loads(line)
    print("===", name, "N=", n)
    with io.open(os.path.join(outdir, name + ".keys.txt"), 'w', encoding='utf-8', newline='\n') as w:
        for k in sorted(first.keys()):
            v = first[k]
            s = v if isinstance(v, str) else repr(v)
            w.write("%-16s %-10s %6d  %s\n" % (k, type(v).__name__, len(s), s[:300].replace('\n', '\\n')))
    print(open(os.path.join(outdir, name + ".keys.txt"), encoding='utf-8').read())
