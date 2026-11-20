"""Mint a working session for the HiDevLab IDE host and probe the port proxies.

Flow (reverse-engineered from assets/web-ide.DS5x5S1G.js):
    POST /hidevlabgatewayservice/...:hidevlabservice/hidevlabservice/webIde/checkStatus/<env>
      -> data.ideRequestUrl      # https://online-sz01.hicomputing.huawei.com/?serverId=container_...
    GET  <ideRequestUrl>        # with the hidevlab `sessionId` cookie
      -> Set-Cookie: accessToken=IDE...   # authorises the IDE host

Then GET https://online-sz01.hicomputing.huawei.com/proxy/<port>/ with that cookie.

Usage:
    python -B build/_webide_session.py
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
PORTS = ["9500", "9501", "9508"]
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
)


def main():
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

    url = HOST + GW + "/hidevlabservice/webIde/checkStatus/" + ENV
    r = s.post(url, data="{}", timeout=25)
    info = r.json()
    print("checkStatus: %d  status=%s" % (r.status_code, info.get("data", {}).get("status")))
    ide = info["data"]["ideRequestUrl"]
    print("ideRequestUrl: %s" % ide)

    r2 = s.get(ide, timeout=30)
    print("ide page: %d  len=%d" % (r2.status_code, len(r2.text)))
    tok = s.cookies.get("accessToken")
    print("accessToken: %s" % (tok[:24] + "..." if tok else "NONE"))
    host_ck = {c.name: c.value for c in s.cookies if "hicomputing" in (c.domain or "")}
    print("cookies for ide host: %s" % list(host_ck))
    COOKIES_OUT.write_text(json.dumps(host_ck, ensure_ascii=False, indent=1), encoding="utf-8")

    base = "https://online-sz01.hicomputing.huawei.com"
    for p in PORTS:
        for path in ("/proxy/%s/" % p, "/proxy/%s" % p):
            try:
                rr = s.get(base + path, timeout=20)
            except Exception as exc:  # noqa: BLE001
                print("  %-18s EXC %s" % (path, exc))
                continue
            body = " ".join(rr.text.split())[:180]
            print("  %-18s %d  %s" % (path, rr.status_code, body))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
