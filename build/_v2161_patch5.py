import io
p = "build/v2161_verify.py"
s = io.open(p, encoding="utf-8").read()
old = "    ub_budget()"
assert s.count(old) >= 1
s = s.replace(old, "    ub_budget()\n    sync_lint()", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("hooked")
