import io
p = r"build\v414_faith\_v414_mbcheck.py"
s = io.open(p, encoding="utf-8", newline="").read()
s = s.replace('''print("row0==i          %d/%d" % (ok_row0, tot))''',
'''# structural check: v373 ships the v313 "head = global F[0:c], tail = wrap from
# xbe" order, so the SET of written j must equal ALL global hits (both batches),
# while the ORDER is not ascending.  A plain single-batch full scan would be
# ascending AND the same set => the order is the discriminator.
xk = (np.fromfile(os.path.join(d, "x.bin"), dtype=np.float32).astype(np.float64)).reshape(n, -1)
yk = (np.fromfile(os.path.join(d, "y.bin"), dtype=np.float32).astype(np.float64)).reshape(m, -1)
r2 = np.float32(0.02) * np.float32(0.02)
r2 = float(r2)
same_set = 0
for i in range(m):
    dd = ((xk - yk[i]) ** 2).sum(axis=1)
    hits = np.nonzero(dd <= r2)[0]
    js = r1[i * k:(i + 1) * k]
    got = js[js >= 0]
    if len(got) == len(hits) and set(got.tolist()) == set(hits.tolist()):
        same_set += 1
    if i < 3:
        print("  q=%d  hits(all)=%s" % (i, hits.tolist()))
        print("        got      =%s" % (got.tolist(),))
print("set(j) == all global hits  %d/%d  (order differs from ascending => wrap)" % (same_set, tot))
print("row0==i          %d/%d" % (ok_row0, tot))''')
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("patched", len(s))
