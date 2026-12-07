import json, urllib.request, base64, os, re, io

OUT = r"D:\cann_gcc_2026_mfg\build\gitcodemine\ds"
os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0"}

def get(url):
    req = urllib.request.Request(url, headers=H)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()

files = ["cann_bench_all_cases.csv", "cann_bench_all_cases.json", "cannjudge_problems_full.json",
         "unique_problems.json", "open_operator_specs.csv", "operator_names.txt",
         "points_analysis_report.md", "README.md", "cann_bench_operators.json"]
for f in files:
    url = "https://api.gitcode.com/api/v5/repos/meipork/cann-learning-dataset/contents/" + f
    try:
        j = json.loads(get(url).decode("utf-8", "replace"))
        raw = base64.b64decode(j["content"])
        open(os.path.join(OUT, f), "wb").write(raw)
        print(f, len(raw))
    except Exception as e:
        print("FAIL", f, type(e).__name__, e)
