import os
n = 0
for root, dirs, files in os.walk("refs/others"):
    for f in sorted(files):
        p = os.path.join(root, f).replace("\\", "/")
        n += 1
        print("%6d  %s" % (os.path.getsize(p), p))
print("total files:", n)
