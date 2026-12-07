# -*- coding: utf-8 -*-
"""Discover repos: GitCode site search + guess probe, GitHub API search."""
import json, re, time, urllib.parse, urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def get(url, timeout=30):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()


def probe_gitcode(owner, repo):
    try:
        b = get(f"https://gitcode.com/api/v5/repos/{owner}/{repo}")
        d = json.loads(b)
        return {"ok": True, "full_name": d.get("full_name"), "desc": (d.get("description") or "")[:100],
                "default_branch": d.get("default_branch"), "updated_at": d.get("updated_at"),
                "pushed_at": d.get("pushed_at"), "html": d.get("html_url"), "size": d.get("size")}
    except urllib.error.HTTPError as e:
        return {"ok": False, "code": e.code}
    except Exception as e:
        return {"ok": False, "err": str(e)[:80]}


def gc_search(q):
    url = "https://gitcode.com/search?q=" + urllib.parse.quote(q) + "&type=repository"
    try:
        b = get(url).decode("utf-8", "replace")
    except Exception as e:
        return {"err": str(e)[:80]}
    links = re.findall(r'href="(/[A-Za-z0-9_%.-]+/[A-Za-z0-9_%.-]+)"', b)
    seen = []
    for l in links:
        if l.count("/") == 2 and l not in seen and not l.startswith("/search"):
            seen.append(l)
    return {"len": len(b), "links": seen[:30], "hit": q.lower() in b.lower()}


def gh_search(q):
    for attempt in range(2):
        try:
            b = get("https://api.github.com/search/repositories?q=" + urllib.parse.quote(q) + "&per_page=10", 20)
            d = json.loads(b)
            return [{"full_name": i["full_name"], "desc": (i.get("description") or "")[:80],
                     "pushed": i["pushed_at"], "stars": i["stargazers_count"]} for i in d.get("items", [])]
        except Exception as e:
            err = str(e)[:60]
            time.sleep(2)
    return {"err": err}


if __name__ == "__main__":
    guesses = [
        ("AI4SE", "ascendc-workflow"), ("AI4SE", "pypto-pro-workflow"),
        ("organic_compound", "BatchNorm3D-CANN"), ("qq_41667743", "AscendCKernelBench"),
        ("weixin_70386148", "Ascend-c-test-rmsnorm"),
        ("Leon210111", "AscendC"), ("csqqwe", "AscendC"),
        ("2402", "87740845"), ("skytosky", "AscendC"), ("sunkafei", "AscendC"),
    ]
    for o, r in guesses:
        print("GC", o, r, json.dumps(probe_gitcode(o, r), ensure_ascii=False))
        time.sleep(0.3)
    for q in ["AscendCKernelBench", "BatchNorm3D-CANN", "ascendc-workflow", "pypto-pro-workflow",
              "Ascend-c-test-rmsnorm", "Ascend 算子 竞赛", "AscendC 算子挑战赛", "CANNBot"]:
        print("GCS", q, json.dumps(gc_search(q), ensure_ascii=False)[:900])
        time.sleep(0.3)
    for q in ["AscendC 算子挑战赛", "ascend-operator-tackling", "Ascend-S7", "ascendc-2024-final",
              "CANNBot", "Ascend 算子竞赛"]:
        print("GHS", q, json.dumps(gh_search(q), ensure_ascii=False)[:900])
        time.sleep(1.0)
