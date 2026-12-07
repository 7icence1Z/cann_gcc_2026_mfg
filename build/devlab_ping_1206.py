import json
import pathlib
import requests

SECRET = pathlib.Path(".secret")
sid = (SECRET / "webide_session.txt").read_text(encoding="utf-8").strip()
info = json.loads((SECRET / "agent_info.json").read_text(encoding="utf-8"))

HOST = "https://hidevlab.huawei.com"
GW = "/hidevlabgatewayservice/com.huawei.ipd.hicomputing.lab:hidevlabservice"
ENV = "2123632912856330240"
IDE = "https://online-sz01.hicomputing.huawei.com"

s = requests.Session()
s.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Content-Type": "application/json;charset=UTF-8",
    "Origin": HOST,
    "Referer": HOST + "/web-ide-console?devEnvId=" + ENV,
    "Cookie": sid,
})
r = s.post(HOST + GW + "/hidevlabservice/webIde/checkStatus/" + ENV, data="{}", timeout=30)
print("checkStatus:", r.status_code, r.text[:400])
d = r.json().get("data") or {}
ide_url = d.get("ideRequestUrl", "")
if ide_url:
    query = ide_url.split("?", 1)[1]
    s.headers["Origin"] = IDE
    s.headers["Referer"] = ide_url
    port = info["port"]
    url = f"{IDE}/proxy/{port}/ping?{query}"
    rr = s.get(url, headers={"X-Tok": info["token"]}, timeout=15)
    print("ping:", rr.status_code, rr.text[:400])
