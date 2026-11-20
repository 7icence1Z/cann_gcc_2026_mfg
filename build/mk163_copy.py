import io, os, shutil, hashlib
src = "ops/radius/v156-emptyprobe"       # 已实测探针分支在用例 2 上确实执行（0.01875）
dst = "ops/radius/v163-structread"
if os.path.isdir(dst):
    shutil.rmtree(dst)
shutil.copytree(src, dst)
for root, _, fs in os.walk(dst):
    for f in sorted(fs):
        p = os.path.join(root, f)
        print("  %-52s %6d B" % (p.replace(chr(92), "/"), os.path.getsize(p)))
