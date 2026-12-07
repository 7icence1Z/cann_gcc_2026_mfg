# -*- coding: utf-8 -*-
"""Test GitCode raw access variants (418 workaround)."""
import json, sys, time, urllib.parse, urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
BASE = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
        "Referer": "https://gitcode.com/", "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}


def code(url, hdr=None, timeout=30):
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=hdr or BASE), timeout=timeout)
        b = r.read()
        return r.status, len(b), b[:80]
    except urllib.error.HTTPError as e:
        return e.code, 0, b""
    except Exception as e:
        return "ERR", 0, str(e)[:60].encode()


r = "qq_41667743/AscendCKernelBench"
# get download_url from API for README.md
api = json.loads(urllib.request.urlopen(urllib.request.Request(
    f"https://gitcode.com/api/v5/repos/{r}/contents/", headers=BASE), timeout=30).read())
for it in api:
    if it["name"] in ("README.md", "README_anti_hack.md", "CLAUDE.md"):
        print("API", it["name"], it.get("download_url"))
        if it.get("download_url"):
            print("  dl:", code(it["download_url"]))
            time.sleep(2)
print("rawmain:", code(f"https://raw.gitcode.com/{r}/raw/main/README.md"))
time.sleep(2)
print("blobs:", code(f"https://raw.gitcode.com/{r}/blobs/main/README.md"))
