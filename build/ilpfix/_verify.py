import hashlib, io, os, sys

files = [r"build/ilpfix/REPORT.md", r"build/ilpfix/EVIDENCE.md"]
for f in files:
    b = open(f, "rb").read()
    t = b.decode("utf-8")
    crlf = b.count(b"\r\n")
    ctrl = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in "\n\t"]
    bad = t.count("\ufffd")
    lines = t.count("\n")
    print("%-28s %7d B  %4d lines  md5=%s  CRLF=%d  ctrl=%d  U+FFFD=%d"
          % (os.path.basename(f), len(b), lines, hashlib.md5(b).hexdigest(), crlf, len(ctrl), bad))

# report must be <= 1 page-ish
for f in files:
    t = io.open(f, encoding="utf-8").read()
    assert "\ufffd" not in t
print("OK")
