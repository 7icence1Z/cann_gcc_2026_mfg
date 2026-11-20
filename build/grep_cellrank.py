import io
L = io.open("build/cellrank/REPORT.md", encoding="utf-8").read().splitlines()
print("lines:", len(L))
for i, ln in enumerate(L, 1):
    if ("4601" in ln) or ("linchpin" in ln.lower()) or ("\u652f\u70b9" in ln) or ("\u94a2\u9762" in ln):
        print("%4d | %s" % (i, ln[:160]))
