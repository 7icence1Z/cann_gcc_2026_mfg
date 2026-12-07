"""Characterize the 418: endpoint / content / size."""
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


def sess():
    s = requests.Session()
    s.trust_env = False
    s.headers.update({"User-Agent": UA, "Accept": "*/*", "Cookie": COOKIE, "X-Tok": TOK})
    return s


def put(name, raw):
    s = sess()
    body = json.dumps({"path": "/tmp/" + name, "b64": base64.b64encode(raw).decode()})
    r = s.post(BASE + "/put?" + QUERY, data=body,
               headers={"Content-Type": "application/json;charset=UTF-8"}, timeout=(10, 120))
    return r.status_code


def run(cmd):
    s = sess()
    r = s.post(BASE + "/run?" + QUERY, data=json.dumps({"cmd": cmd, "timeout": 60}),
               headers={"Content-Type": "application/json;charset=UTF-8"}, timeout=(10, 90))
    return r.status_code


def sh(cmd):
    s = sess()
    r = s.get(BASE + "/sh?cmd=" + requests.utils.quote(cmd) + "&timeout=60", timeout=(10, 90))
    return r.status_code


FOR = b"for t in a b; do echo $t; done\n"
UNAME = b"uname -a\n"
BIG = b"# filler\n" * 700          # ~6.3 KB -> b64 ~8.4 KB
BIG2 = b"# filler\n" * 4000        # ~36 KB -> b64 ~48 KB

tests = [
    ("put_for", lambda: put("t_for.sh", FOR)),
    ("put_uname", lambda: put("t_uname.sh", UNAME)),
    ("put_6k", lambda: put("t_6k.txt", BIG)),
    ("put_36k", lambda: put("t_36k.txt", BIG2)),
    ("put_for_again", lambda: put("t_for2.sh", FOR)),
    ("run_uname", lambda: run("uname -a")),
    ("run_for", lambda: run("for t in a b; do echo $t; done")),
    ("run_simple", lambda: run("nproc")),
    ("sh_nproc", lambda: sh("nproc")),
    ("sh_uname", lambda: sh("uname -a")),
]

for name, fn in tests:
    try:
        print("%-14s %d" % (name, fn()))
    except Exception as exc:  # noqa: BLE001
        print("%-14s EXC %s" % (name, exc))
