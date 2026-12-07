"""Find which short command trips CloudWAF on POST /run."""
import json
import pathlib

import requests

COOKIE = pathlib.Path("build/devlab9502_out/.cookie").read_text(encoding="utf-8").strip()
QUERY = pathlib.Path("build/devlab9502_out/.query").read_text(encoding="utf-8").strip()
BASE = "https://online-sz01.hicomputing.huawei.com/proxy/9502"
TOK = "4ae7e82805d1041313df732d68c39ad8"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36")

cmds = [
    "uname -a",
    "nproc",
    "free -g",
    "df -h /workspace",
    "npu-smi info",
    "ls -la /workspace",
    "which msprof",
    "cat /usr/local/Ascend/ascend-toolkit/latest/compiler/version.info",
    "echo '=== host ==='",
    "head -2",
]

for c in cmds:
    s = requests.Session()
    s.trust_env = False
    s.headers.update({"User-Agent": UA, "Accept": "*/*", "Cookie": COOKIE, "X-Tok": TOK})
    try:
        r = s.post(BASE + "/run?" + QUERY, data=json.dumps({"cmd": c, "timeout": 60}),
                   headers={"Content-Type": "application/json;charset=UTF-8"}, timeout=(10, 90))
        txt = r.text[:100].replace("\n", " ")
        print("%-70s %d %s" % (c, r.status_code, txt if r.status_code != 200 else ""))
    except Exception as exc:  # noqa: BLE001
        print("%-70s EXC %s" % (c, exc))
