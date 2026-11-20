"""Final round on the IDE host: carry serverId in the query, and dump the workbench HTML.

Hypothesis: the edge WAF authorises by URL shape (`/?serverId=...` is 200, `/anything` is 401),
so the port proxy probably needs the same query carried along:
    /proxy/<port>/?serverId=container_...&machineType=container&applySource=5&userType=4

Usage:
    python -B build/_webide_ide2.py
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SESSION_FILE = ROOT / ".secret" / "webide_session.txt"

HOST = "https://hidevlab.huawei.com"
GW = "/hidevlabgatewayservice/com.huawei.ipd.hicomputing.lab:hidevlabservice"
ENV = "2123632912856330240"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
)


def clip(txt, n=140):
    return " ".join(txt.split())[:n]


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
    m = re.search(r"(https://[^/]+)/(\?.*)$", ide_url)
    base, query = m.group(1), m.group(2)
    print("base  = %s" % base)
    print("query = %s" % query)

    page = s.get(ide_url, timeout=30)
    tok = s.cookies.get("accessToken")
    print("page  = %d  %d B  token=%s" % (page.status_code, len(page.text), (tok or "")[:16]))
    (ROOT / "build" / "_webide_workbench.html").write_text(page.text, encoding="utf-8")

    hdrs = {
        "User-Agent": UA,
        "Accept": "*/*",
        "Referer": ide_url,
        "Origin": base,
        "Cookie": "accessToken=" + (tok or ""),
    }
    tries = []
    for port in ("9500", "9501", "9508"):
        tries += [
            "%s/proxy/%s/%s" % (base, port, query),
            "%s/proxy/%s%s" % (base, port, query),
            "%s/absproxy/%s/%s" % (base, port, query),
        ]
    for u in tries:
        try:
            rr = requests.get(u, headers=hdrs, timeout=15, allow_redirects=False)
        except Exception as exc:  # noqa: BLE001
            print("  %s\n     EXC %s" % (u.replace(base, ""), exc))
            continue
        print("  %-46s %d %s" % (u.replace(base, "")[:46], rr.status_code, clip(rr.text, 90)))

    # 工作台 HTML 里找 ws / serverId / 端口线索
    html = page.text
    print("\n--- workbench html sniff ---")
    for needle in ("webSocket", "serverId", "wsUrl", "tunnel", "commit", "quality", "port", "/proxy/"):
        for mm in re.finditer(needle, html, re.I):
            a = max(0, mm.start() - 90)
            print("  [%s] ...%s..." % (needle, " ".join(html[a:mm.end() + 90].split())))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
