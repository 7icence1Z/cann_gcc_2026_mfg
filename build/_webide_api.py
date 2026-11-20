"""Call the HiDevLab webIde API to obtain the authorized IDE URL (ideRequestUrl).

The console SPA (assets/web-ide.DS5x5S1G.js) does:
    Q.post(`/hidevlabservice/webIde/checkStatus/${devEnvId}`)   -> { data: { status, ideRequestUrl, ... } }
    Q.get (`/hidevlabservice/webIde/resourceInfo/${devEnvId}`)
with axios baseURL `/hidevlabgatewayservice/com.huawei.ipd.hicomputing.lab:hidevlabservice`.

This script tries the plausible mount points and prints status + body head.

Usage:
    python -B build/_webide_api.py
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
COOKIE_FILE = ROOT / ".secret" / "webide_session.txt"

HOST = "https://hidevlab.huawei.com"
GW = "/hidevlabgatewayservice/com.huawei.ipd.hicomputing.lab:hidevlabservice"
ENV = "2123632912856330240"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
)

CANDIDATES = [
    ("POST", HOST + GW + "/hidevlabservice/webIde/checkStatus/" + ENV, {}),
    ("GET", HOST + GW + "/hidevlabservice/webIde/checkStatus/" + ENV, None),
    ("GET", HOST + GW + "/hidevlabservice/webIde/resourceInfo/" + ENV, None),
    ("GET", HOST + GW + "/hidevlabservice/webIde/getQuickStart/" + ENV, None),
    ("POST", HOST + "/hidevlabservice/webIde/checkStatus/" + ENV, {}),
    ("GET", HOST + "/hidevlabservice/webIde/resourceInfo/" + ENV, None),
]


def clip(txt, n=900):
    txt = " ".join(txt.split())
    return txt[:n] + ("…" if len(txt) > n else "")


def main():
    import requests

    cookie = COOKIE_FILE.read_text(encoding="utf-8").strip()
    s = requests.Session()
    s.headers.update(
        {
            "User-Agent": UA,
            "Cookie": cookie,
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json;charset=UTF-8",
            "Origin": HOST,
            "Referer": HOST + "/web-ide-console?devEnvId=" + ENV,
        }
    )
    for method, url, body in CANDIDATES:
        try:
            if method == "POST":
                r = s.post(url, data=json.dumps(body), timeout=25)
            else:
                r = s.get(url, timeout=25)
        except Exception as exc:  # noqa: BLE001
            print("%-4s %s\n     EXC %s" % (method, url, exc))
            continue
        print("%-4s %s\n     -> %d  %s" % (method, url, r.status_code, clip(r.text)))
        # 尝试把 ideRequestUrl 抠出来
        try:
            obj = r.json()
        except Exception:  # noqa: BLE001
            continue
        blob = json.dumps(obj, ensure_ascii=False)
        for key in ("ideRequestUrl", "requestUrl", "url", "token"):
            if key in blob:
                print("     ** contains %r **" % key)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
