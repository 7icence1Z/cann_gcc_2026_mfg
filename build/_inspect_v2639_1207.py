import hashlib
import pathlib
import sys

sys.path.insert(0, "tools")
import cannjudge as cj

SID = "6b1597b185ad43bbe0650608"
r = cj.request("GET", "/api/submissions/" + SID)
d = r.get("data", r)
print("SID:", SID, "status:", d.get("status"), "score:", d.get("score"), "create_time:", d.get("create_time"))
for k in ("tiling_h", "tiling_key_h", "host_cpp", "kernel_cpp"):
    val = d.get(k)
    if val is not None:
        b = val.encode("utf-8")
        print(f"  judge {k}: {len(b)} B md5={hashlib.md5(b).hexdigest()}")
for i, item in enumerate(d.get("result") or [], 1):
    print(
        f"  c{i:02d} type={item.get('type')} status={item.get('testcase_status')} "
        f"time={item.get('time')} prec={item.get('precision_ratio')} msg={(item.get('msg') or '')[:80]}"
    )

print("\nLocal dirs:")
for dname in ("devlab_tmp/v2636-infer-only", "devlab_tmp/v2639-p0-emptyfall-xray", "devlab_tmp/v2639-xray-p0"):
    p = pathlib.Path(dname) / "op_kernel" / "radius.cpp"
    if p.exists():
        b = p.read_bytes()
        print(f"  {p}: {len(b)} B md5={hashlib.md5(b).hexdigest()}")
