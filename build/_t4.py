import io
P = r"build\VERDICTS_1204.md"
t = io.open(P, encoding="utf-8", newline="").read()
L = t.split("\n")
print("bytes=%d lines=%d crlf=%d" % (len(t.encode('utf-8')), len(L), t.count("\r\n")))
print("--- last 24 lines ---")
for i, l in enumerate(L[-24:], len(L)-23):
    print("%4d %s" % (i, l))
