import io, hashlib, os
base = r"ops\radius\v2335-us4-fma"
pkg  = r"ops\radius\v2378-csrgate"
files = ["op_kernel/radius.cpp", "op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"]
print("%-34s %9s %-34s %s" % ("file", "bytes", "md5", "vs base"))
for f in files:
    pb = os.path.join(base, f.replace("/", os.sep)); pp = os.path.join(pkg, f.replace("/", os.sep))
    b = io.open(pb, "rb").read(); p = io.open(pp, "rb").read()
    mb = hashlib.md5(b).hexdigest(); mp = hashlib.md5(p).hexdigest()
    same = "IDENTICAL" if mb == mp else "CHANGED"
    print("%-34s %9d %s %s" % (f, len(p), mp, same))
    print("   crlf=%d  lone_cr=%d  ff=%d" % (p.count(b"\r\n"), p.count(b"\r") - p.count(b"\r\n"), p.count(b"\x0c")))
print("--- notes ctrl ---")
t = io.open(os.path.join(pkg, "NOTES.md"), encoding="utf-8", newline="").read()
print("NOTES bytes=%d crlf=%d ctrl=%r" % (len(t.encode('utf-8')), t.count("\r\n"),
      [c for c in t if ord(c) < 0x20 and c not in "\n\t"]))
print("fffd=%d" % t.count("\ufffd"))
