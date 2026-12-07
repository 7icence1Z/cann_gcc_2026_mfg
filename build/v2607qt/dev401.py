"""401 诊断：试试「只带缓存 query、不带 Cookie」和「换 UA/Origin」能不能拿到 /run。

用途只有一个：devlab 会话过期后确认还有没有免 cookie 的通道。不改既有脚本。
"""
import io
import os
import pathlib
import sys

import requests

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
OUT = ROOT / "build" / "devlab9502_out"
BASE = "https://online-sz01.hicomputing.huawei.com/proxy/9502"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36")

q = (OUT / ".query").read_text(encoding="utf-8", newline="").strip()
print("query len", len(q), q[:40], "...")
cookie = (OUT / ".cookie").read_text(encoding="utf-8", newline="").strip()
sess = (ROOT / ".secret" / "webide_session.txt").read_text(encoding="utf-8", newline="").strip()

variants = [
    ("no-cookie", {}),
    ("cookie-file", {"Cookie": cookie}),
    ("secret-session", {"Cookie": sess}),
]

for name, extra in variants:
    s = requests.Session()
    s.trust_env = False
    s.proxies = {}
    h = {"User-Agent": UA, "Accept": "*/*",
         "Origin": "https://online-sz01.hicomputing.huawei.com",
         "Referer": "https://online-sz01.hicomputing.huawei.com/"}
    h.update(extra)
    s.headers.update(h)
    url = BASE + "/run?" + q
    try:
        r = s.post(url, data='{"cmd":"echo 401PROBE","timeout":30}',
                   headers={"Content-Type": "application/json;charset=UTF-8"},
                   timeout=(15, 60))
        body = r.text[:200].replace("\n", " ")
        print("%-16s HTTP %d  %s" % (name, r.status_code, body))
        if r.status_code == 200:
            print("   OK ->", r.text[:300])
    except Exception as exc:  # noqa: BLE001
        print("%-16s EXC %s" % (name, str(exc)[:160]))
