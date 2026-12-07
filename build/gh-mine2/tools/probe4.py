# -*- coding: utf-8 -*-
"""Round 2 discovery: GitCode user repos + GitHub repo search for workflow repos."""
import json, re, sys, time, urllib.parse, urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def get(url, timeout=25):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read().decode("utf-8", "replace")


def gc_user(u):
    try:
        d = json.loads(get(f"https://gitcode.com/api/v5/users/{u}/repos?per_page=100"))
        if isinstance(d, list):
            return [(x.get("full_name"), (x.get("pushed_at") or "")[:10], (x.get("description") or "")[:60]) for x in d]
        return d
    except Exception as e:
        return {"err": str(e)[:60]}


def gh_search(q):
    try:
        d = json.loads(get("https://api.github.com/search/repositories?q=" + urllib.parse.quote(q) + "&per_page=10"))
        return [(x["full_name"], x["pushed_at"][:10], (x.get("description") or "")[:70], x["stargazers_count"]) for x in d.get("items", [])]
    except Exception as e:
        return {"err": str(e)[:60]}


if __name__ == "__main__":
    for u in ["Leon210111", "csqqwe", "skytosky", "sunkafei", "2402_87740845", "AI4SE", "weixin_70386148", "qq_41667743", "organic_compound"]:
        print("GC_USER", u, json.dumps(gc_user(u), ensure_ascii=False)[:900])
        time.sleep(0.4)
    for q in ["ascendc-workflow", "pypto-pro-workflow", "ascend workflow agent", "AscendC 算子 多Agent",
              "CANNBot trace", "星辰杯 Ascend", "华强杯 Ascend", "Ascend 算子 竞赛 复盘"]:
        print("GH_SEARCH", q, json.dumps(gh_search(q), ensure_ascii=False)[:1000])
        time.sleep(1.5)
    for q in ["ascendc-workflow", "pypto-pro-workflow", "CANNBot", "算子挑战赛", "AscendC"]:
        b = get("https://gitcode.com/search?q=" + urllib.parse.quote(q) + "&type=repository")
        names = re.findall(r'"full_name":"([^"]+)"', b)
        paths = re.findall(r'"path":"(/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)"', b)
        print("GC_SEARCH", q, "full_names", list(dict.fromkeys(names))[:15], "paths", list(dict.fromkeys(paths))[:15])
        time.sleep(0.5)
