import hashlib, sys, io

P = r"ops\radius\v940-c2vec\op_kernel\radius.cpp"
raw = open(P, "rb").read()
print("bytes", len(raw), "md5", hashlib.md5(raw).hexdigest().upper())
print("CRLF", raw.count(b"\r\n"), "bare CR", raw.count(b"\r") - raw.count(b"\r\n"), "LF", raw.count(b"\n"))

txt = open(P, "r", encoding="utf-8", newline="").read()
lines = txt.split("\n")
print("split-LF lines:", len(lines))

targets = [221, 277, 394, 424, 633, 635, 815, 817, 1527, 1611, 1614, 1678]
for n in targets:
    print("%4d | %s" % (n, lines[n - 1].rstrip("\n")))
