import io, os
p = os.path.join(r"D:\cann_gcc_2026_mfg", "build", "real_shape_bn40.py")
t = io.open(p, encoding="utf-8").read()
old = "    ('c4-n24025-m7585-k64-f32-ign',    24025,  7585, 2, 64, 6.0, 'f32', 1, True),\n"
assert t.count(old) == 1
t = t.replace(old, "")
assert t.count("\r\n") == 0
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("patched, CASES lines kept:", sum(1 for l in t.split("\n") if l.startswith("    ('c")))
