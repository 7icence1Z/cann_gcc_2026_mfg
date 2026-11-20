import importlib.util, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SPEC = importlib.util.spec_from_file_location("ref_api", os.path.join(ROOT, "tools", "ref_api.py"))
ref = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(ref)
# 对照：by > 1 且 ign = 1 时，attr 与 attrlocal 才**应该**不同
specs = [
    dict(tag="by2_ign1", bx=2, by=2, n=600, m=150, d=2, r=1.0, ign=True),
    dict(tag="by4_ign1", bx=2, by=4, n=600, m=150, d=2, r=1.0, ign=True),
]
for i, s in enumerate(specs):
    c = ref.gen_case(seed=992200 + i, n=s["n"], m=s["m"], d=s["d"], k=32, r=s["r"],
                     bx=s["bx"], by=s["by"], ignore_same=s["ign"], dtype="f32")
    p = os.path.join(HERE, "ctl_%s.json" % s["tag"])
    ref.dump_case(c, p)
    print("wrote", p, "bx=%d by=%d ign=%s" % (s["bx"], s["by"], s["ign"]))
