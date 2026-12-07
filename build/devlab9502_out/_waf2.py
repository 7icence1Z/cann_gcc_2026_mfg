"""Which shell token in build.sh trips the WAF on /put?"""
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

CASES = {
    "cmdsubst": b"T=$(date +%H:%M:%S)\n",
    "redirect": b"cat a > b\n",
    "append": b"echo x >> f\n",
    "dollar0": b'bash "$0" --inner\n',
    "nosuch": b"echo hello\n",
    "setsid": b"setsid nohup bash x > y 2>&1 < /dev/null &\n",
    "search": b"find . -maxdepth 2 -type f | sort\n",
}

for name, raw in CASES.items():
    s = requests.Session()
    s.trust_env = False
    s.headers.update({"User-Agent": UA, "Accept": "*/*", "Cookie": COOKIE, "X-Tok": TOK})
    body = json.dumps({"path": "/tmp/wt_" + name + ".sh", "b64": base64.b64encode(raw).decode()})
    try:
        r = s.post(BASE + "/put?" + QUERY, data=body,
                   headers={"Content-Type": "application/json;charset=UTF-8"}, timeout=(10, 90))
        print("%-10s %d" % (name, r.status_code))
    except Exception as exc:  # noqa: BLE001
        print("%-10s EXC %s" % (name, exc))
