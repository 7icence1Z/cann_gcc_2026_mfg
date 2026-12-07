# -*- coding: utf-8 -*-
"""Probe GitCode /contents/ for existence; inspect search page payload."""
import json, re, sys, time, urllib.parse, urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def get(url, timeout=30):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()


def contents_ok(owner, repo, ref=None):
    u = f"https://gitcode.com/api/v5/repos/{owner}/{repo}/contents/"
    if ref:
        u += f"?ref={ref}"
    try:
        d = json.loads(get(u))
        return {"ok": True, "n": len(d), "names": [x["name"] for x in d][:12]}
    except urllib.error.HTTPError as e:
        return {"ok": False, "code": e.code}
    except Exception as e:
        return {"ok": False, "err": str(e)[:80]}


if __name__ == "__main__":
    guesses = [
        ("weixin_70386148", "Ascend-c-test-rmsnorm"),
        ("AI4SE", "ascendc-workflow"), ("AI4SE", "pypto-pro-workflow"),
        ("organic_compound", "BatchNorm3D-CANN"), ("qq_41667743", "AscendCKernelBench"),
        ("Leon210111", "AscendC"), ("csqqwe", "AscendC"), ("skytosky", "AscendC"),
        ("sunkafei", "AscendC"), ("2402_87740845", "CANNBot"),
    ]
    for o, r in guesses:
        print("GC", o, r, json.dumps(contents_ok(o, r), ensure_ascii=False))
        time.sleep(0.2)
    # inspect search page for embedded payload markers
    b = get("https://gitcode.com/search?q=" + urllib.parse.quote("AscendCKernelBench") + "&type=repository").decode("utf-8", "replace")
    for marker in ["__NUXT__", "__NEXT_DATA__", "window.__", "repository", "AscendCKernelBench"]:
        print("MARK", marker, b.count(marker))
    idx = b.find("AscendCKernelBench")
    print("CTX", b[max(0, idx - 300):idx + 300].replace("\n", " ")[:600])
