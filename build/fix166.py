import io
kp = "ops/radius/v166-oneflip/op_kernel/radius.cpp"
s = io.open(kp, encoding="utf-8").read()
s = s.replace("    if (a.probe) {\n        (void)0;\n", "    if (a.probe) {\n", 1)
io.open(kp, "w", encoding="utf-8", newline="\n").write(s)
print("kernel bytes =", len(s.encode("utf-8")))
for ln, line in enumerate(s.splitlines(), 1):
    if 196 <= ln <= 206:
        print("  %4d| %s" % (ln, line))
