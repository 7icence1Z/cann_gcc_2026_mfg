import io, os, shutil
from pathlib import Path
base = Path("ops/radius/v128-capfill")
for name, ratio, note in [("v129-cap40", 400, "0.40K"), ("v130-cap52", 520, "0.52K")]:
    dst = Path("ops/radius") / name
    if dst.exists(): shutil.rmtree(dst)
    shutil.copytree(base, dst)
    k = dst / "op_kernel" / "radius.cpp"
    s = io.open(k, encoding="utf-8").read()
    assert s.count("(k * 456 + 500) / 1000") == 1
    s = s.replace("(k * 456 + 500) / 1000", "(k * %d + 500) / 1000" % ratio)
    io.open(k, "w", encoding="utf-8", newline="\n").write(s)
    n = dst / "NOTES.md"
    t = io.open(n, encoding="utf-8").read()
    t = t.replace("# v128-capfill", "# %s" % name).replace("round(0.456·K)", "round(%s)" % note)
    t = t.replace("(k * 456 + 500) / 1000;   // 0.456K：K=32 ⇒ 15", "(k * %d + 500) / 1000;   // %s" % (ratio, note))
    t = t.replace("RADIUS_POLICY=capfill`", "RADIUS_POLICY=capfill RADIUS_CAPR=%d`" % ratio)
    io.open(n, "w", encoding="utf-8", newline="\n").write(t)
    print(name, "kernel", os.path.getsize(k), "notes", os.path.getsize(n))
