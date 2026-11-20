"""Try every plausible port-forwarding prefix on the IDE host with a fresh token.

VS Code-family servers use different conventions:
    openvscode-server / code-server : /proxy/<port>/
    coder (absproxy)                : /absproxy/<port>/
    jetbrains-ish                   : /-/{port}/
    some Huawei builds              : /port/<port>/ , /p/<port>/

Each candidate is probed with the full browser header set (Referer + Origin + accessToken).

Usage:
    python -B build/_webide_proxy.py [port ...]
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SESSION_FILE = ROOT / ".secret" / "webide_session.txt"
COOKIES_OUT = ROOT / ".secret" / "webide_cookies.json"

HOST = "https://hidevlab.huawei.com"
GW = "/hidevlabgatewayservice/com.huawei.ipd.hicomputing.lab:hidevlabservice"
ENV = "2123632912856330240"
IDE = "https://online-sz01.hicomputing.huawei.com"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
)

PATTERNS = [
    "/absproxy/%s/",
    "/absproxy/%s",
    "/proxy/%s/",
    "/proxy/%s",
    "/-%s/",
    "/p/%s/",
    "/port/%s/",
    "/%s/",
]


def clip(txt, n=120):
    return " ".join(txt.split())[:n]


def main(ports):
    import requests

    sid = SESSION_FILE.read_text(encoding="utf-8").strip()
    s = requests.Session()
    s.headers.update(
        {
            "User-Agent": UA,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Content-Type": "application/json;charset=UTF-8",
            "Origin": HOST,
            "Referer": HOST + "/web-ide-console?devEnvId=" + ENV,
            "Cookie": sid,
        }
    )
    r = s.post(HOST + GW + "/hidevlabservice/webIde/checkStatus/" + ENV, data="{}", timeout=25)
    ide_url = r.json()["data"]["ideRequestUrl"]
    s.get(ide_url, timeout=30)
    tok = s.cookies.get("accessToken")
    print("token=%s" % (tok[:20] + "..." if tok else "NONE"))

    hdrs = {
        "User-Agent": UA,
        "Accept": "*/*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": ide_url,
        "Origin": IDE,
        "Cookie": "accessToken=" + (tok or ""),
    }
    for port in ports:
        for pat in PATTERNS:
            path = pat % port
            try:
                rr = requests.get(IDE + path, headers=hdrs, timeout=15, allow_redirects=False)
            except Exception as exc:  # noqa: BLE001
                print("  %-22s EXC %s" % (path, exc))
                continue
            print("  %-22s %d %-24s %s" % (path, rr.status_code, rr.headers.get("content-type", "")[:24], clip(rr.text)))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:] or ["9500", "9501", "9508"])
