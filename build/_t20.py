import io, hashlib, os
p = r"build\c5csr_REPORT.md"
raw = io.open(p, "rb").read()
t = raw.decode("utf-8")
print("c5csr_REPORT.md  %d B / %d lines / md5 %s" % (len(raw), t.count("\n")+1, hashlib.md5(raw).hexdigest()))
print("  CRLF=%d  bareCR=%d  FFFD=%d  ctrl=%d" % (
    t.count("\r\n"), t.count("\r") - t.count("\r\n"),
    t.count(u"\ufffd"), len([c for c in t if ord(c) < 0x20 and c not in "\n\t"])))
print("=== 章节 ===")
for ln in t.split("\n"):
    if ln.startswith("#"):
        print("   " + ln[:120])
