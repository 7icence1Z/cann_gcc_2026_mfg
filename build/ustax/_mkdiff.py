import sys, difflib, pathlib, hashlib
base = pathlib.Path(r"D:\cann_gcc_2026_mfg\ops\radius")
out  = pathlib.Path(r"D:\cann_gcc_2026_mfg\build\ustax")
pairs = [
 ("v2202-c5-cidfold","v2323-v2202-best"),
 ("v2323-v2202-best","v2335-us4-fma"),
 ("v2335-us4-fma","v2474-t4tab"),
 ("v2474-t4tab","v2517-us4defma"),
 ("v2474-t4tab","v2499-c3off"),
 ("v2202-c5-cidfold","v2474-t4tab"),
]
for a,b in pairs:
    fa = base/a/"op_kernel"/"radius.cpp"
    fb = base/b/"op_kernel"/"radius.cpp"
    la = fa.read_bytes().decode("utf-8").split("\n")
    lb = fb.read_bytes().decode("utf-8").split("\n")
    d = list(difflib.unified_diff(la,lb,fromfile=f"{a}/op_kernel/radius.cpp",tofile=f"{b}/op_kernel/radius.cpp",lineterm="",n=3))
    name = f"diff_{a.split('-')[0]}__{b.split('-')[0]}.diff"
    (out/name).write_text("\n".join(d),encoding="utf-8",newline="\n")
    adds = sum(1 for x in d if x.startswith("+") and not x.startswith("+++"))
    dels = sum(1 for x in d if x.startswith("-") and not x.startswith("---"))
    print(f"{a} -> {b}: lines {len(la)}->{len(lb)}  +{adds}/-{dels}  diff_lines={len(d)} -> {name}")
