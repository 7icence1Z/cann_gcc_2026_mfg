"""Separate "path blocked" from "request missing something" on the IDE host.

Control group = the URL from the user's saved cURL (a workbench static asset) which their
browser fetched successfully.  If that 200s for us but /proxy/<port>/ 401s, the WAF allows
the static tree and the proxy needs an extra ticket.  If both 401, our request shape is
globally insufficient (header/cookie we still lack).

Usage:
    python -B build/_webide_battery.py
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SESSION_FILE = ROOT / ".secret" / "webide_session.txt"

HOST = "https://hidevlab.huawei.com"
GW = "/hidevlabgatewayservice/com.huawei.ipd.hicomputing.lab:hidevlabservice"
ENV = "2123632912856330240"
IDE = "https://online-sz01.hicomputing.huawei.com"
COMMIT = "871f1d904834ee78db1c4585e2f14f65c119374a"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
)

TARGETS = [
    ("static asset (control)", "/stable-%s/static/out/vs/workbench/api/worker/extensionHostWorkerMain.js" % COMMIT),
    ("favicon", "/favicon.ico"),
    ("proxy 9500", "/proxy/9500/"),
    ("proxy 9508", "/proxy/9508/"),
]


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
    r = s.post(HOST + GW + "/hidevlabservice/webIde/checkStatus/" + ENV, data="{}", timeout=25)
    ide_url = r.json()["data"]["ideRequestUrl"]
    s.get(ide_url, timeout=30)
    jar = {c.name: c.value for c in s.cookies}
    print("jar keys: %s" % sorted(jar))

    # 浏览器真会发的全套头
    s.headers.update(
        {
            "Accept": "*/*",
            "Referer": IDE + "/?serverId=container_2123632920112455680_0&machineType=container",
            "Origin": IDE,
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
            "Sec-CH-UA": '"Chromium";v="157", "Google Chrome";v="157", "Not=A?Brand";v="99"',
            "Sec-CH-UA-Mobile": "?0",
            "Sec-CH-UA-Platform": '"Windows"',
        }
    )
    # 让 requests 把 IDE 域的 cookie 全带上
    for k, v in jar.items():
        if k.startswith("HWWA") or k == "accessToken":
            s.cookies.set(k, v, domain="online-sz01.hicomputing.huawei.com")

    for label, path in TARGETS:
        try:
            rr = s.get(IDE + path, timeout=20)
        except Exception as exc:  # noqa: BLE001
            print("  %-24s EXC %s" % (label, exc))
            continue
        body = " ".join(rr.text.split())[:110]
        print("  %-24s %d  ct=%-22s len=%-6d %s"
              % (label, rr.status_code, (rr.headers.get("content-type") or "")[:22], len(rr.text), body))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
