"""Probe the 9502 proxy: try auth/query variants, print status + first bytes."""
import pathlib
import sys

import requests

sys.path.insert(0, str(pathlib.Path("build").resolve()))
import devlab9502 as C  # noqa: E402

BASE = C.BASE
COOKIE = C._cookie()
TOK = C._token()
OLDQ = pathlib.Path(".secret/ide_query.txt").read_text(encoding="utf-8").strip()
UA = C.UA

variants = [
    ("plain", BASE + "/ping", {"Cookie": COOKIE, "X-Tok": TOK}),
    ("plain-notok", BASE + "/ping", {"Cookie": COOKIE}),
    ("oldquery", BASE + "/ping?" + OLDQ, {"Cookie": COOKIE, "X-Tok": TOK}),
    ("oldquery-notok", BASE + "/ping?" + OLDQ, {"Cookie": COOKIE}),
    ("root", BASE + "/", {"Cookie": COOKIE, "X-Tok": TOK}),
    ("root-query", BASE + "/?" + OLDQ, {"Cookie": COOKIE, "X-Tok": TOK}),
]

for name, url, hdr in variants:
    s = requests.Session()
    s.trust_env = False
    s.headers.update({"User-Agent": UA, "Accept": "*/*", "Origin": "https://online-sz01.hicomputing.huawei.com"})
    s.headers.update(hdr)
    try:
        r = s.get(url, timeout=(10, 30), allow_redirects=False)
        body = r.text[:200].replace("\n", " ")
        print("%-16s %d  %s  loc=%s" % (name, r.status_code, body, r.headers.get("location", "")))
    except Exception as exc:  # noqa: BLE001
        print("%-16s EXC %s: %s" % (name, type(exc).__name__, exc))
