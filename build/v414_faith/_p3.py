import io
p = r"build\v414_faith\gen_kernel.py"
s = io.open(p, encoding="utf-8", newline="").read()

old = '''ARMS = (
    # (arm, patch kind, how many extra CompareScalar)
    ("a", None, 0),
    ("b", "cs", 1),
    ("c", "cbar", 0),
    ("d", "dnb", 0),
    ("e", "cs", 2),
    ("f", "cs", 4),
)'''
new = '''# Arm G = duplicate `GatherMask` (same dst, same src, same mask -> idempotent):
# prices the block that an "all-zero chunk" gate could skip.
G_ANCHOR = ("                GatherMask(sel, ixs, mk8.ReinterpretCast<uint32_t>(), "
            "true, nvu, {1, 1, 0, 0}, selv);\\n")
G_REPL = (G_ANCHOR +
          "                GatherMask(sel, ixs, mk8.ReinterpretCast<uint32_t>(), "
          "true, nvu, {1, 1, 0, 0}, selv);   // [v414-G] extra compaction (idempotent)\\n")

ARMS = (
    # (arm, patch kind, how many extra CompareScalar)
    ("a", None, 0),
    ("b", "cs", 1),
    ("c", "cbar", 0),
    ("d", "dnb", 0),
    ("e", "cs", 2),
    ("f", "cs", 4),
    ("g", "gm", 0),
)'''
assert s.count(old) == 1
s = s.replace(old, new)

old = '''    if kind == "dnb":'''
new = '''    if kind == "gm":
        assert src.count(G_ANCHOR) == 1, "GatherMask anchor not unique: %d" % src.count(G_ANCHOR)
        return src.replace(G_ANCHOR, G_REPL)
    if kind == "dnb":'''
assert s.count(old) == 1
s = s.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("arm G added")
