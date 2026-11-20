import difflib, pathlib

a = pathlib.Path(r"ops/radius/v115-suffixlocal")
b = pathlib.Path(r"ops/radius/v173-closedattrg")
fa = {str(p.relative_to(a)) for p in a.rglob("*") if p.is_file()}
fb = {str(p.relative_to(b)) for p in b.rglob("*") if p.is_file()}
print("only_v115:", sorted(fa - fb))
print("only_v173:", sorted(fb - fa))
for f in sorted(fa & fb):
    ta = (a / f).read_text(encoding="utf-8", errors="replace").splitlines()
    tb = (b / f).read_text(encoding="utf-8", errors="replace").splitlines()
    d = list(difflib.unified_diff(ta, tb, fromfile="v115/" + f, tofile="v173/" + f, lineterm="", n=1))
    if d:
        ch = sum(1 for x in d if x[:1] in "+-" and not x.startswith(("+++", "---")))
        print("=" * 20, f, "changed:", ch)
        print("\n".join(d))
