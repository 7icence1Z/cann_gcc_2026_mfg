import re, sys, pathlib
root = pathlib.Path(r"D:\cann_gcc_2026_mfg\ops\radius")
pkgs = ["v1943-us4-bd8","v2064-us4-bd8-cap2k","v2143-us4-lowb","v2185-us4-tu-pipe",
        "v2187-us4-c2c8-vec","v2189-host-qabstar","v2191-us4-b12","v2196-c2c8-bcastsub"]
pat = re.compile(r"(sid|读数|判题|c1|c2|c7|c8|回退|regress|根因|结论|未发|均分|B\s*=|blockDim)")
for p in pkgs:
    f = root / p / "NOTES.md"
    if not f.exists():
        print("MISSING", p); continue
    lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
    print("="*100); print("PKG", p, "lines", len(lines))
    for i, ln in enumerate(lines[:16], 1):
        print(f"{i:4d}| {ln}")
    print("  --- matched ---")
    n = 0
    for i, ln in enumerate(lines, 1):
        if i <= 16: continue
        if pat.search(ln) and len(ln) < 400:
            print(f"{i:4d}| {ln}")
            n += 1
            if n >= 30: break
