import io
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
lines = s.split("\n")
for j in range(604, 645):
    print("  %4d| %r" % (j+1, lines[j]))
