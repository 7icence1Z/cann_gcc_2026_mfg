import io, os, hashlib
P = r"build\VERDICTS_1204.md"
b = io.open(P, "rb").read()
t = b.decode("utf-8")
print("bytes=%d lines=%d crlf=%d md5=%s" % (len(b), t.count("\n"), t.count("\r\n"), hashlib.md5(b).hexdigest()))
L = t.split("\n")
print("--- 末尾 20 行 ---")
for i, s in enumerate(L[-20:], len(L)-19):
    print("%4d | %s" % (i, s.rstrip()[:170]))
