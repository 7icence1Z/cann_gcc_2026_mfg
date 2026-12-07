import io, sys, re
sys.stdout.reconfigure(encoding="utf-8")
s = io.open(r"build/cb01/c6gate/cov.py", encoding="utf-8").read()
i = s.index("KEYS = (")
print(s[i:i + 700])
