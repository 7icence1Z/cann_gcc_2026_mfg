import importlib.util, sys, time
sys.stdout.reconfigure(encoding="utf-8")
spec = importlib.util.spec_from_file_location("cg", r"build/cb01/c6gate/cov.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
gx, gy = m.clustered(4096, 10400, 2, 16)
c = m.mkcase(gx, gy, 1.0, 16)
for w in ("new","hoist"):
    t0=time.time()
    raw, d = m.run(m.compose(w), c, "cal-%s"%w, 40)
    st = m.stats(raw, d, 10400)
    print(w, "%.1fs"%(time.time()-t0), "chunks", st["nchunk"], "rok", st["nrok"], "ok", st["ok"],
          "m4q", st["tot"][2], "m4slots", st["tot"][4], "seg", st["tot"][12], "seggm", st["tot"][13],
          "qgm", st["tot"][16], "hits", st["hits"], "qscan", st["tot"][1], "bytes", len(raw))
