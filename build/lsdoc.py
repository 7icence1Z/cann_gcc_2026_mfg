import io, os, glob
for pat in ["*.md", "docs/*.md", "ops/*.md", "ops/radius/*.md", "docs/research/*", "refs/others/*"]:
    print("=== " + pat)
    for p in sorted(glob.glob(pat)):
        if os.path.isdir(p): print("  [dir]", p); continue
        print("  %8d  %s" % (os.path.getsize(p), p))
