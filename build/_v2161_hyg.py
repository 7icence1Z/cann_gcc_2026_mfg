import io, os, re, hashlib
pkg = r"ops/radius/v2161-c4-vecfold"
up = ["op_host/radius.cpp", "op_host/radius_tiling.h"]
import glob
files = []
for pat in ("op_host/*.cpp", "op_host/*.h", "op_kernel/*.h", "op_kernel/*.cpp"):
    files += sorted(glob.glob(os.path.join(pkg, pat)))
tot = 0
print("包内文件：")
for f in files:
    b = open(f, "rb").read()
    crlf = b.count(b"\r\n")
    tot += len(b)
    print("  %-46s %7d B  CRLF=%d  md5=%s" % (os.path.relpath(f, pkg), len(b), crlf, hashlib.md5(b).hexdigest()[:8]))
print("  合计 = %d B  (门 < 390000)  %s" % (tot, "OK" if tot < 390000 else "FAIL"))
print()
# 括号平衡 / 禁用 API / 关键标志
k = open(os.path.join(pkg, "op_kernel/radius.cpp"), encoding="utf-8").read()
print("括号平衡：{ %d  } %d  %s" % (k.count("{"), k.count("}"), "OK" if k.count("{") == k.count("}") else "FAIL"))
banned = ["And<uint8_t>", "And<int32_t>", "Muls<int32_t>", "Duplicate<int64_t>", "Select(",
          "CAST_FLOOR", "Add<int32_t>", "PRINTF(", "getenv("]
print("禁用 API 扫描：")
for b in banned:
    n = k.count(b)
    print("   %-20s %d %s" % (b, n, "OK" if n == 0 else ("<-- 检查" if b != "PRINTF(" else "")))
print()
h = open(os.path.join(pkg, "op_kernel/radius.cpp"), encoding="utf-8").read()
print("noinline 次数 =", h.count("noinline"))
hos = open(os.path.join(pkg, "op_host/radius.cpp"), encoding="utf-8").read()
print("GetWorkspaceSizes(1)[0] =", re.findall(r"GetWorkspaceSizes\(1\)\[0\]\s*=\s*[^;]+;", hos))
print("blockDim 赋值行：")
for ln in hos.split("\n"):
    if "blockDim" in ln and "=" in ln:
        print("   " + ln.strip()[:110])
print()
print("vfold/vf1/vf2/vf3 出现次数：", k.count("vfold"), k.count("vf1"), k.count("vf2"), k.count("vf3"))
