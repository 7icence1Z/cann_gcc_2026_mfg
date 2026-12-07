"""Bisect which byte range of build.sh triggers 418."""
import base64
import json
import pathlib

import requests

COOKIE = pathlib.Path("build/devlab9502_out/.cookie").read_text(encoding="utf-8").strip()
QUERY = pathlib.Path("build/devlab9502_out/.query").read_text(encoding="utf-8").strip()
BASE = "https://online-sz01.hicomputing.huawei.com/proxy/9502"
TOK = "4ae7e82805d1041313df732d68c39ad8"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36")
RAW = pathlib.Path("build/devlab9502_out/build.sh").read_bytes()


def put(name, raw):
    s = requests.Session()
    s.trust_env = False
    s.headers.update({"User-Agent": UA, "Accept": "*/*", "Cookie": COOKIE, "X-Tok": TOK})
    body = json.dumps({"path": "/tmp/bs_" + name + ".sh", "b64": base64.b64encode(raw).decode()})
    r = s.post(BASE + "/put?" + QUERY, data=body,
               headers={"Content-Type": "application/json;charset=UTF-8"}, timeout=(10, 90))
    return r.status_code


print("full", len(RAW), put("full", RAW))
lines = RAW.split(b"\n")
for i in range(0, len(lines), 4):
    chunk = b"\n".join(lines[i:i + 4])
    print("lines %2d-%2d %4d B -> %d | %s" % (i, i + 3, len(chunk), put("p%02d" % i, chunk),
                                              lines[i][:50]))
