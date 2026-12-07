import io, os, re
d = r"D:\cann_gcc_2026_mfg\build\cb01\hunt\_radius"
kw = ["网格","grid","hash","哈希","Morton","Hilbert","排序","sort","前缀和","prefix","scan",
      "Cube","matmul","矩阵乘","FixPipe","SIMT","位掩码","bitmask","ballot","warp","原子","atomic",
      "AABB","early","早停","剪枝","top-K","topk","KD-tree","nanoflann","八叉","octree","z-order",
      "cell","桶","bucket","CSR","稀疏","均匀","随机","聚类","cluster","randn","分布"]
out = []
for fn in sorted(os.listdir(d)):
    p = os.path.join(d, fn)
    if not fn.endswith(".md") or "_paths" in fn: continue
    t = io.open(p, encoding='utf-8', errors='replace').read()
    tag = fn.split('__')[-1][:60]
    cnt = {}
    for k in kw:
        c = len(re.findall(re.escape(k), t, re.I))
        if c: cnt[k] = c
    out.append((tag, len(t), cnt))
buf = []
for tag, n, cnt in out:
    buf.append("== %s  (%d B)" % (tag, n))
    buf.append("   " + "  ".join("%s:%d" % (k, v) for k, v in sorted(cnt.items(), key=lambda x: -x[1])))
io.open(os.path.join(d, "_kw.txt"), 'w', encoding='utf-8', newline='\n').write("\n".join(buf))
print("\n".join("== %s (%d B) :: %s" % (t[:40], n, " ".join(list(c)[:8])) for t, n, c in out))
