import importlib.util, os
ROOT = os.getcwd()
SPEC = importlib.util.spec_from_file_location("ref_api", os.path.join(ROOT, "tools", "ref_api.py"))
ref = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(ref)
import inspect
print("gen_case signature:", inspect.signature(ref.gen_case))
c = ref.gen_case(seed=7000001, n=600, m=150, d=2, k=32, r=1.0, bx=2, by=1, ignore_same=False, dtype="f32")
print("n=", c.n, "m=", c.m, "d=", c.d, "bx=", c.bx, "by=", c.by)
print("px=", list(c.px))
print("py=", list(c.py))
