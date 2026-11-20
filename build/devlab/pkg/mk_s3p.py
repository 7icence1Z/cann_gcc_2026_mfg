"""Stage s3p = S3' (count-pass early exit), staged from the v373-ntab baseline.

`c` is consumed ONLY as `ch = min(c, k)` (the tail loop keys off `cnt`, never off `c`), so
clamping the count at `k` is exactly equivalent -- not an approximation.  Cost: 12 characters
of loop condition + one comment line.  Expected: dense shapes stop the count pass at K/rho
lanes instead of n/bx; 0-hit shapes (E family) never reach k => must be a bit-exact no-op.
"""
import pathlib
import shutil

ROOT = pathlib.Path("build/devlab/pkg")
SRC = "ops/radius/v373-ntab"
NAME = "s3p"
FILES = ["op_kernel/radius.cpp", "op_kernel/radius_tiling.h",
         "op_kernel/tiling_key_radius.h", "op_host/radius.cpp"]

OLD = """            for (int64_t t = xb; t < xbe; ++t) {
                if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {"""
NEW = """            // [S3'] c 只以 ch=min(c,k) 被消费（尾趟看 cnt、不看 c）⇒ c 数到 k 即停，精确等价
            for (int64_t t = xb; t < xbe && c < k; ++t) {
                if (RadiusDist2<DD, FP16>(xbase, t, y0, y1, y2) <= r2) {"""


def main():
    dst = ROOT / NAME
    if dst.exists():
        shutil.rmtree(dst)
    for rel in FILES:
        p = dst / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes((pathlib.Path(SRC) / rel).read_bytes().replace(b"\r\n", b"\n"))
    k = dst / "op_kernel/radius.cpp"
    before = k.stat().st_size
    t = k.read_bytes().decode("utf-8")
    assert t.count(OLD) == 1, "count-loop needle found %d times" % t.count(OLD)
    t = t.replace(OLD, NEW)
    assert "\r" not in t
    k.write_bytes(t.encode("utf-8"))
    after = k.stat().st_size
    print("staged %s   radius.cpp %d -> %d  (+%d B)" % (dst, before, after, after - before))
    i = t.index(NEW)
    print("---- patched region ----")
    print("\n".join(t[i - 120:i + len(NEW) + 200].splitlines()))


if __name__ == "__main__":
    main()
