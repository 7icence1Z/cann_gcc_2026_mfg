import io, sys, json, re
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
d = json.load(open("build/goldenheist/raw/01.bin", encoding="utf-8-sig"))
m = d["result"][0]["msg"]
print("msg len", len(m))
open("build/goldenheist/raw/01_msg_compile.txt", "w", encoding="utf-8", newline="\n").write(m)
# 找任何看起来像 shape / 用例 / 输入的信息
for pat in ["-D", "shapes", "shape", "tiling", "case", "case_", "input", "ptr", "radius.py", "golden", "npu", "test"]:
    hits = [mm.start() for mm in re.finditer(pat, m, re.I)]
    print(f"{pat:12s} {len(hits)}")
print("---- first 3000 ----")
print(m[:3000])
print("---- last 1500 ----")
print(m[-1500:])
