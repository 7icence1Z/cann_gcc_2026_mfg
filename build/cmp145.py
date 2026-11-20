import io
def fails(p):
    return [l.strip() for l in io.open(p, encoding="utf-8", errors="replace").read().splitlines() if l.startswith("FAIL")]
a = fails("build/v145_gate.log"); b = fails("build/v114_ctl.log"); c = fails("build/v114_own.log")
print("v145(prefixg) FAIL lines =", len(a))
print("v114(prefixg) FAIL lines =", len(b), " identical set:", a == b)
print("v114(suffixskip) FAIL lines =", len(c), " identical set:", a == c)
if a and b and a != b:
    sa, sb = set(a), set(b)
    print("only in v145:", len(sa - sb)); [print("  +", x[:100]) for x in list(sa - sb)[:3]]
    print("only in v114:", len(sb - sa)); [print("  -", x[:100]) for x in list(sb - sa)[:3]]
