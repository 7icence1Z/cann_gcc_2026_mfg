"""Try checkStatus (webIde) with the new cookie to mint a fresh proxy query."""
import json
import pathlib
import requests

COOKIE = pathlib.Path("build/devlab9502_out/.cookie").read_text(encoding="utf-8").strip()
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36")
HOST = "https://hidevlab.huawei.com"
GW = "/hidevlabgatewayservice/com.huawei.ipd.hicomputing.lab:hidevlabservice"
ENV = "2123632912856330240"

s = requests.Session()
s.trust_env = False
s.headers.update({"User-Agent": UA, "Accept": "*/*",
                  "Content-Type": "application/json;charset=UTF-8",
                  "Origin": HOST, "Cookie": COOKIE,
                  "Referer": HOST + "/web-ide-console?devEnvId=" + ENV})
try:
    r = s.post(HOST + GW + "/hidevlabservice/webIde/checkStatus/" + ENV, data="{}", timeout=30)
    print("checkStatus", r.status_code, r.text[:800])
except Exception as exc:  # noqa: BLE001
    print("EXC", type(exc).__name__, exc)

# also try plain page
try:
    r = s.get("https://online-sz01.hicomputing.huawei.com/", timeout=30, allow_redirects=False)
    print("console root", r.status_code, r.headers.get("location"), len(r.text))
except Exception as exc:  # noqa: BLE001
    print("EXC2", type(exc).__name__, exc)
