import importlib.util, sys, time
sys.stdout.reconfigure(encoding="utf-8")
spec = importlib.util.spec_from_file_location("cg", r"build/cb01/c6gate/cov.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
for w in ("new","par","hoist"):
    t0=time.time(); e=m.compose(w); print(w, e, "%.1fs"%(time.time()-t0))
