import io, hashlib
p = "ops/radius/v2161-c4-vecfold/NOTES.md"
b = open(p, "rb").read()
t = b.decode("utf-8")
ctrl = [c for c in t if ord(c) < 0x20 and c not in "\n\t"]
print("NOTES.md %d B  CRLF=%d  控制字符=%d  md5=%s" % (len(b), b.count(b"\r\n"), len(ctrl), hashlib.md5(b).hexdigest()[:8]))
