import importlib.util, os
ROOT = os.getcwd()
SPEC = importlib.util.spec_from_file_location("ref_api", os.path.join(ROOT, "tools", "ref_api.py"))
ref = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(ref)
c = ref.gen_case(seed=7000001, n=600, m=150, d=2, k=32, r=1.0, bx=2, by=1, ignore_same=False, dtype="f32")
print("type:", type(c))
print("fields:", getattr(c, "_fields", None) or dir(c))
try:
    print("dict:", {k: (list(v) if hasattr(v,'__len__') and not isinstance(v,str) else v) for k,v in c._asdict().items()})
except Exception as e:
    print("asdict fail", e)
    for f in ("x","y","ptr_x","ptr_y","k","r","ign"):
        if hasattr(c, f):
            v = getattr(c, f)
            print(f, "=", (list(v)[:8] if hasattr(v,'__len__') else v))
