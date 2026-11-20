import io
p = "tools/radius_hostsim.py"
raw = open(p, "rb").read()
try:
    s = raw.decode("utf-8")
    print("utf-8 strict OK, chars =", len(s))
except UnicodeDecodeError as e:
    print("utf-8 strict FAIL:", e)
    s = raw.decode("utf-8", "surrogateescape")
    print("surrogateescape OK, chars =", len(s))
print("CRLF count =", raw.count(b"\r\n"), " LF-only =", raw.count(b"\n") - raw.count(b"\r\n"))
