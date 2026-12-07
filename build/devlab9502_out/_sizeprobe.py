"""Find max /put body size (b64) before HTTP 500."""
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

for kb in (8, 12, 16, 20, 24, 32, 48, 64):
    raw = b"#" * (kb * 1024)
    s = requests.Session()
    s.trust_env = False
    s.headers.update({"User-Agent": UA, "Accept": "*/*", "Cookie": COOKIE, "X-Tok": TOK})
    body = json.dumps({"path": "/tmp/sz_%d.txt" % kb, "b64": base64.b64encode(raw).decode()})
    try:
        r = s.post(BASE + "/put?" + QUERY, data=body,
                   headers={"Content-Type": "application/json;charset=UTF-8"}, timeout=(10, 120))
        print("raw=%2dKB body=%2dKB -> %d %s" % (kb, len(body) // 1024, r.status_code, r.text[:80]))
    except Exception as exc:  # noqa: BLE001
        print("raw=%2dKB EXC %s" % (kb, exc))
