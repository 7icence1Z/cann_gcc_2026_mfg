import io
L = io.open("ops/radius/v170-hostwin/op_host/radius.cpp", encoding="utf-8").read().splitlines()
for i, l in enumerate(L, 1):
    if "winMode" in l or "WIN_MODE" in l or "ORPHAN" in l:
        for j in range(max(0, i - 6), min(len(L), i + 3)):
            print("%4d %s" % (j + 1, L[j]))
        print("    ----")
