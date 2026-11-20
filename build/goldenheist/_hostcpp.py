import io, sys, json

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
d = json.load(open("build/goldenheist/raw/t_01.bin", encoding="utf-8"))
for f in d["data"]["files"]:
    if f["path"] in ("op_host/radius.cpp", "op_kernel/radius.cpp"):
        print("=" * 30, f["path"], len(f["content"]))
        print(f["content"])
