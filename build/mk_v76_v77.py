import io, shutil
from pathlib import Path

JOBS = [("v72-probefilled", "v76-fillcount"), ("v70-probeB", "v77-hitcount")]
for src, dst in JOBS:
    s_dir = Path("ops/radius") / src
    d_dir = Path("ops/radius") / dst
    if d_dir.exists():
        shutil.rmtree(d_dir)
    shutil.copytree(s_dir, d_dir)
    k = d_dir / "op_kernel" / "radius.cpp"
    s = io.open(k, encoding="utf-8").read()
    old = "a.seg ? kProbe : 0"
    assert s.count(old) == 1, (src, s.count(old))
    s = s.replace(old, "kProbe", 1)   # 无条件触发：不再门控 ignore_same_index
    io.open(k, "w", encoding="utf-8", newline="\n").write(s)
    print(dst, "kernel", len(s.encode("utf-8")), "B")
