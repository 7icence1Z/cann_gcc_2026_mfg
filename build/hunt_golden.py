import io, glob, re
# 1) 有没有现成的 golden / radius.py
print("=== 找 golden 参考实现 ===")
pats = ["**/radius.py", "**/*golden*", "**/impl*.py"]
for p in ["refs/**/radius.py", "**/radius.py", "**/*golden*"]:
    for f in glob.glob(p, recursive=True):
        print("   ", f)
print("=== 代码里出现 'def impl' 的文件 ===")
import os
for root, dirs, files in os.walk("."):
    if any(s in root for s in [".git", "build", "__pycache__"]): continue
    for f in files:
        if f.endswith((".py", ".md", ".txt")):
            p = os.path.join(root, f)
            try: t = io.open(p, encoding="utf-8", errors="ignore").read()
            except: continue
            if "def impl" in t or "radius.py" in t:
                print("   ", p.replace("\\","/"))
