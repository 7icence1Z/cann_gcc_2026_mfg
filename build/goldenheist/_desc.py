import json, re, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
d = json.load(open("build/api/p_api_problems_6af1ca066bd0f9be379a6c84.json", encoding="utf-8"))
desc = d["desc"]
print("len", len(desc))
print("URLS:", re.findall(r"https?://[^\s)\]\u3010\u3011,;\uff0c\u3002]+", desc))
for kw in ("radius.py", "impl", "golden", "参考", "用例", "测试点", "python", "输入"):
    idxs = [m.start() for m in re.finditer(kw, desc)]
    print(kw, len(idxs))
print("---- last 1500 chars ----")
print(desc[-1500:])
