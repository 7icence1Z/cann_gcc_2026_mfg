# -*- coding: utf-8 -*-
"""Test GitCode contents API inline base64 content."""
import base64, json, sys, time, urllib.parse, urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36", "Referer": "https://gitcode.com/"}


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40).read()


for ref in ["main", ""]:
    u = "https://gitcode.com/api/v5/repos/qq_41667743/AscendCKernelBench/contents/README_anti_hack.md"
    if ref:
        u += f"?ref={ref}"
    try:
        d = json.loads(get(u))
        print("KEYS", ref, list(d)[:8], "size", d.get("size"), "enc", d.get("encoding"))
        c = d.get("content")
        if c:
            txt = base64.b64decode(c).decode("utf-8", "replace")
            print("HEAD:", txt[:300].replace("\n", " | "))
    except Exception as e:
        print("ERR", ref, str(e)[:100])
    time.sleep(1)
