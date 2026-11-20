import io, os, difflib
BASE = "ops/radius/v115-suffixlocal/op_kernel/radius.cpp"
base = io.open(BASE, encoding="utf-8").read().splitlines()
for pk in ["v182-pyslice","v184-orphanempty","v187-splitb0","v188-pystart","v190-pynorm","v189-suffixnoign"]:
    p = "ops/radius/%s/op_kernel/radius.cpp" % pk
    if not os.path.exists(p):
        print("== %s MISSING" % pk); continue
    other = io.open(p, encoding="utf-8").read().splitlines()
    d = list(difflib.unified_diff(base, other, "v115", pk, n=3, lineterm=""))
    print("=" * 70)
    print("== %s   (diff lines=%d)" % (pk, len(d)))
    for ln in d:
        print(ln)
