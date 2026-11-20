import io, sys, json

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

idxmap = {}
for tag, f in (("p1_", "probesp1_.tsv"), ("re_", "probesre_.tsv")):
    for ln in open("build/goldenheist/" + f, encoding="utf-8"):
        if not ln.strip() or ln.startswith("idx\t"):
            continue
        cols = ln.rstrip("\n").split("\t")
        if len(cols) < 6 or not cols[0].isdigit():
            continue
        i, path, code, nbytes, ctype = cols[0], cols[1], cols[2], cols[3], cols[4]
        head = ""
        try:
            head = open(f"build/goldenheist/raw/{tag}{int(i):02d}.bin", "rb").read()[:600].decode("utf-8", "replace")
        except FileNotFoundError:
            pass
        head = head.replace("\\", "\\\\").replace("`", "'").replace("|", "\\|").replace("\n", "\\n").replace("\r", "")
        idxmap[(tag, i)] = (path, code, nbytes, ctype, head)

print("| # | 请求路径 | 状态 | 字节 | 响应前 300 字符（转义） | 结论 |")
print("|---|---|---|---|---|---|")
for (tag, i), (path, code, nbytes, ctype, head) in sorted(idxmap.items(), key=lambda kv: (kv[0][0], kv[0][1])):
    print(f"| {tag}{i} | `{path}` | {code} | {nbytes} | `{head[:150]}` | |")

print()
print("=== 06 reason 解码 ===")
raw = open("build/goldenheist/raw/p1_06.bin", "rb").read()
print(raw.decode("utf-8", "replace"))
print("=== 03 body ===")
print(open("build/goldenheist/raw/p1_03.bin", "rb").read().decode("utf-8", "replace")[:300])
print("=== 04 operators 全文 ===")
print(open("build/goldenheist/raw/p1_04.bin", "rb").read().decode("utf-8", "replace")[:1200])
