import json, urllib.request, base64, os, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
OUT = r"D:\cann_gcc_2026_mfg\build\gitcodemine\skill"
os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0"}
def get(url):
    req = urllib.request.Request(url, headers=H)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()

base = "https://api.gitcode.com/api/v5/repos/meipork/skill/contents/"
names = ["910B3算子极限优化_自主循环SOP.md", "skill.md", "cannbot优化skill.md", "CANNJudge提交-返回.md", "README.md"]
for n in names:
    try:
        import urllib.parse
        u = base + urllib.parse.quote(n)
        j = json.loads(get(u).decode("utf-8", "replace"))
        raw = base64.b64decode(j["content"])
        safe = n.replace("/", "_")
        open(os.path.join(OUT, safe), "wb").write(raw)
        print(n, len(raw))
    except Exception as e:
        print("FAIL", n, type(e).__name__, e)
