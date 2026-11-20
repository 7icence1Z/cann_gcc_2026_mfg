import io, os, shutil, hashlib
src = "ops/radius/v157-timeprobe"
dst = "ops/radius/v162-timecalib"
if os.path.isdir(dst):
    shutil.rmtree(dst)
shutil.copytree(src, dst)

# 1) kernel: LAYOUT 0 -> 3 (恒定满量程，专用于标定)
kp = os.path.join(dst, "op_kernel", "radius.cpp")
s = io.open(kp, encoding="utf-8").read()
old = "#define RADIUS_PROBE_LAYOUT 0"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, "#define RADIUS_PROBE_LAYOUT 3")
io.open(kp, "w", encoding="utf-8", newline="\n").write(s)

# 2) NOTES 顶部加一行"本包是标定炮"
np_ = os.path.join(dst, "NOTES.md")
n = io.open(np_, encoding="utf-8").read()
head = "# v162-timecalib — 标定炮（LAYOUT 3，恒定 K=127）\n\n"
head += "> 本包 = `v157-timeprobe` 只改一行 `RADIUS_PROBE_LAYOUT`：0 -> 3。\n"
head += "> 用途：**标定 U（每轮 ns）并顺带量出用例 2 的 base**。\n"
head += "> 解码：用例 1（base 已知 36.637 µs，v115 实测） T1 = 36.637 + 127·U ⇒ U = (T1-36.637)/127；\n"
head += "> 用例 2 的 base2 = T2 - 127·U。下一步用 LAYOUT 0 读 shape。\n\n"
io.open(np_, "w", encoding="utf-8", newline="\n").write(head + n)

print("dst =", dst)
for root, _, fs in os.walk(dst):
    for f in sorted(fs):
        p = os.path.join(root, f)
        print("  %-46s %6d B  md5=%s" % (p.replace(chr(92), "/"), os.path.getsize(p),
              hashlib.md5(open(p, "rb").read()).hexdigest()[:12]))
