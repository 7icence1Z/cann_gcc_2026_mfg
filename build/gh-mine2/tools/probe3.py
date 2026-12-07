# -*- coding: utf-8 -*-
"""Look up users/repos on GitHub + GitCode; parse GitCode nuxt search payload."""
import json, re, time, urllib.parse, urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def get(url, timeout=25):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read().decode("utf-8", "replace")


def gh_user(u):
    try:
        d = json.loads(get(f"https://api.github.com/users/{u}/repos?per_page=100&sort=pushed"))
        return [(x["full_name"], x["pushed_at"][:10], (x.get("description") or "")[:60]) for x in d]
    except Exception as e:
        return {"err": str(e)[:60]}


def gc_user(u):
    for path in [f"https://gitcode.com/api/v5/users/{u}/repos?per_page=100",
                 f"https://gitcode.com/api/v5/users/{u}"]:
        try:
            d = json.loads(get(path))
            return d if isinstance(d, list) else d
        except Exception as e:
            err = str(e)[:50]
    return {"err": err}


if __name__ == "__main__":
    for u in ["Leon210111", "csqqwe", "skytosky", "sunkafei", "2402_87740845", "AI4SE", "ShwStone", "KuaaMU", "linnlh"]:
        print("GH_USER", u, json.dumps(gh_user(u), ensure_ascii=False)[:1200])
        time.sleep(1.2)
    for u in ["Leon210111", "csqqwe", "skytosky", "sunkafei", "2402_87740845", "AI4SE"]:
        print("GC_USER", u, json.dumps(gc_user(u), ensure_ascii=False)[:800])
        time.sleep(0.4)
    # GitCode search payload
    for q in ["Ascend 算子", "AscendC", "CANNBot"]:
        b = get("https://gitcode.com/search?q=" + urllib.parse.quote(q) + "&type=repository")
        m = re.findall(r'"path":"([^"]{2,80})"', b)
        print("GC_SEARCH", q, "n_paths", len(m), m[:20])
        m2 = re.findall(r'gitcode\.com\\?/([A-Za-z0-9_.-]+\\?/[A-Za-z0-9_.-]+)', b)
        print("   hrefs", list(dict.fromkeys(m2))[:20])
        time.sleep(0.4)
