# -*- coding: utf-8 -*-
import subprocess, io, os, re
out = subprocess.run(["git","status","--porcelain","-uall"], capture_output=True, text=True, encoding="utf-8").stdout
paths = []
for line in out.splitlines():
    if not line.strip(): continue
    p = line[3:].strip().strip('"')
    if " -> " in p: p = p.split(" -> ")[-1]
    if os.path.isfile(p): paths.append(p)
print("files to be added/modified:", len(paths))
tot = sum(os.path.getsize(p) for p in paths)
print("total bytes: %.2f MB" % (tot/1048576))
big = sorted(((os.path.getsize(p), p) for p in paths), reverse=True)[:8]
for sz, p in big: print("  %8.1f KB  %s" % (sz/1024, p))

PAT = [b"eyJ1c", b"cannjudge_auth", b"gho_", b"PRIVATE KEY", b"-----BEGIN", b"auth.txt", b"6ad62e95193e507d8e3d7dd7", b"Cookie", b"COOKIE"]
hits = {}
for p in paths:
    try: b = open(p,"rb").read()
    except Exception as e: print("read fail", p, e); continue
    for pat in PAT:
        if pat in b:
            # auth.txt 出现在文档里作为"文件名"是允许的；记录上下文
            hits.setdefault(pat.decode("utf-8","replace"), []).append(p)
for k, v in hits.items():
    print("PATTERN %-22s %d files: %s" % (k, len(v), ", ".join(v[:6])))
print("SCAN DONE")
