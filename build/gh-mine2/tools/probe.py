# -*- coding: utf-8 -*-
"""Probe existence of candidate repos on GitCode / GitHub (read-only, anon)."""
import json, sys, time, urllib.parse, urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


def get(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout).read()


def jget(url, timeout=25):
    try:
        return json.loads(get(url, timeout).decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return {"_http": e.code}
    except Exception as e:
        return {"_err": str(e)[:120]}


GC = "https://api.gitcode.com/api/v5"
candidates = [
    "weixin_70386148/Ascend-c-test-rmsnorm",
    "AI4SE/ascendc-workflow",
    "AI4SE/pypto-pro-workflow",
    "AI4SE/ascendc_workflow",
    "organic_compound/BatchNorm3D-CANN",
    "qq_41667743/AscendCKernelBench",
    "KuaaMU/agent-plugins",
    "KuaaMU/ascend-operator-tackling",
    "Leon210111/ascendc",
    "csqqwe/ascendc",
    "skytosky/ascendc",
    "sunkafei/ascendc",
    "ShwStone/Ascend-S7",
    "linnlh/ascendc-2024-final",
]

out = {}
for c in candidates:
    o, r = c.split("/", 1)
    rec = {}
    g = jget(f"{GC}/repos/{o}/{r}")
    rec["gitcode"] = {k: g.get(k) for k in ("full_name", "html_url", "default_branch", "updated_at", "description", "_http", "_err") if k in g}
    time.sleep(0.2)
    out[c] = rec
    print(json.dumps({c: rec}, ensure_ascii=False))

# user repo listings (GitCode)
for u in ["AI4SE", "organic_compound", "qq_41667743", "Leon210111", "csqqwe", "skytosky", "sunkafei", "2402_87740845", "weixin_70386148"]:
    lst = jget(f"{GC}/users/{u}/repos?per_page=100")
    if isinstance(lst, list):
        print("USER", u, [x.get("full_name") for x in lst][:40])
    else:
        print("USER", u, "ERR", lst)
    time.sleep(0.2)
