import io
L = io.open("tools/radius_ref.py", encoding="utf-8").read().splitlines()
needle = "if excl == " + chr(39) + "attr" + chr(39) + ":"
for i, l in enumerate(L):
    if needle in l:
        print("--- hit L%d ---" % (i + 1))
        for j in range(max(0, i - 3), min(len(L), i + 3)):
            print("%4d %s" % (j + 1, L[j]))
