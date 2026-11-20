import io, glob, hashlib, os
for p in sorted(glob.glob("docs/research/*.md")):
    s = io.open(p, encoding="utf-8").read().splitlines()
    head = next((l for l in s[:12] if l.startswith("#")), s[0][:60] if s else "")
    print("%-42s %6d  %s" % (os.path.basename(p), os.path.getsize(p), head.strip()[:90]))
print()
def h(d):
    m = hashlib.md5()
    for root, dirs, files in sorted(os.walk(d)):
        for f in sorted(files):
            p = os.path.join(root, f)
            m.update(os.path.relpath(p, d).replace("\\","/").encode())
            m.update(open(p, "rb").read())
    return m.hexdigest()
a = h("refs/others/1_submission_1060506pinv/code")
b = h("refs/others/code")
print("pinv dirs identical:", a == b, a[:12])
