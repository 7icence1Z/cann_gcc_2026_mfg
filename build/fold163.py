import io, os
vdir = "ops/radius/v163-structread"
p = os.path.join(vdir, "PROBE.md")
n = os.path.join(vdir, "NOTES.md")
probe = io.open(p, encoding="utf-8").read()
old = io.open(n, encoding="utf-8").read()
io.open(n, "w", encoding="utf-8", newline="\n").write(probe + "\n\n---\n\n" + old)
os.remove(p)
print("NOTES.md bytes =", os.path.getsize(n))
print("PROBE.md exists =", os.path.exists(p))
for f in sorted(os.listdir(vdir)):
    print("  ", f, os.path.getsize(os.path.join(vdir, f)) if os.path.isfile(os.path.join(vdir, f)) else "<dir>")
