# -*- coding: utf-8 -*-
"""Test GitCode endpoints for listing/tree and raw access, with status codes."""
import json, sys, time, urllib.parse, urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def code(url, timeout=30):
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout)
        b = r.read()
        return r.status, len(b), b[:160]
    except urllib.error.HTTPError as e:
        return e.code, 0, b""
    except Exception as e:
        return "ERR", 0, str(e)[:80].encode()


r = "weixin_70386148/Ascend-c-test-rmsnorm"
tests = [
    f"https://gitcode.com/api/v5/repos/{r}/contents/",
    f"https://gitcode.com/api/v5/repos/{r}/contents/API%E9%94%99%E8%AF%AF%E6%B7%B1%E5%BA%A6%E5%88%86%E6%9E%90",
    f"https://gitcode.com/api/v5/repos/{r}/git/trees/main?recursive=1",
    f"https://gitcode.com/{r}/tree/main/API%E9%94%99%E8%AF%AF%E6%B7%B1%E5%BA%A6%E5%88%86%E6%9E%90",
    f"https://raw.gitcode.com/{r}/raw/main/API%E9%94%99%E8%AF%AF%E6%B7%B1%E5%BA%A6%E5%88%86%E6%9E%90/%E4%B8%83%E8%AF%AD%E8%A8%80API%E9%94%99%E8%AF%AF%E6%B7%B1%E5%BA%A6%E5%A4%8D%E7%9B%98%E4%B8%8E%E6%A0%B9%E5%9B%A0%E5%88%86%E6%9E%90.md",
]
for u in tests:
    c, n, head = code(u)
    print(c, n, u[:110])
    print("   ", head[:150])
    time.sleep(3)
