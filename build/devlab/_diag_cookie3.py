# -*- coding: utf-8 -*-
"""第三次诊断：**先像浏览器那样让 WAF 自己发 cookie**，再带 sessionId 打 checkStatus。
理由：单发 sessionId 一律 401+HTML「403 您无权访问」⇒ 挡在 WAF 层（缺 HWWAFSESID/HWWAFSESTIME 这一对，
它们是任何一次普通 GET 的 Set-Cookie 里给的）。requests.Session 会自己收，所以先 GET 一次即可。
"""
import pathlib

import requests

ROOT = pathlib.Path(__file__).resolve().parents[2]
SECRET = ROOT / ".secret"
HOST = "https://online-sz01.hicomputing.huawei.com"
GW = "/hidevlabgatewayservice/com.huawei.ipd.hicomputing.lab:hidevlabservice"
ENV = "2123632912856330240"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36")

sid = (SECRET / "webide_session.txt").read_text(encoding="utf-8").strip()
sid = sid.split("=", 1)[1] if sid.lower().startswith("sessionid=") else sid

s = requests.Session()
s.headers.update({
    "User-Agent": UA,
    "Accept": "*/*",
    "Accept-Language": "zh-CN,zh;q=0.9",
})
pre = HOST + "/web-ide-console?devEnvId=" + ENV
try:
    g = s.get(pre, timeout=30)
    print("GET %s -> %d  cookies now: %s" % (pre, g.status_code, list(s.cookies.keys())))
except Exception as e:
    print("GET exc", e)

s.headers.update({
    "Content-Type": "application/json;charset=UTF-8",
    "Origin": HOST,
    "Referer": pre,
})
s.cookies.set("sessionId", sid, domain="online-sz01.hicomputing.huawei.com")

url = HOST + GW + "/hidevlabservice/webIde/checkStatus/" + ENV
r = s.post(url, data="{}", timeout=30)
print("POST checkStatus -> %d" % r.status_code)
print("sent cookies:", "; ".join("%s" % k for k in s.cookies.keys()))
body = r.text or ""
try:
    j = r.json()
    print("code=%s msg=%s" % (j.get("code"), j.get("msg")))
    d = j.get("data") or {}
    print("data keys:", list(d.keys())[:10])
    u = d.get("ideRequestUrl")
    if u:
        print("IDEURL=YES len=%d" % len(u))
        (SECRET / "ide_url.txt").write_text(u, encoding="utf-8")
except Exception:
    print("html head:", body[:200].replace("\n", " "))
