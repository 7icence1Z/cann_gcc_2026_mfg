import os, glob
for base in ["refs/others"]:
    for root, dirs, files in os.walk(base):
        depth = root.replace("\\","/").count("/")
        if depth <= 2:
            print(root.replace("\\","/"), "->", len(files), "files:", ", ".join(sorted(files)[:8]))
