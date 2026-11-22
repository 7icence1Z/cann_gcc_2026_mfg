# -*- coding: utf-8 -*-
"""看 checkStatus 的**原始**报文（`_devlab.py` 把任何非 200/缺 data 都压成 KeyError，看不到原因）。"""
import pathlib
import sys

import requests

ROOT = pathlib.Path(__file__).resolve().parents[2]   # build/devlab/_diag_cookie.py -> 仓库根
SECRET = ROOT / ".secret"
HOST = "https://online-sz01.hicomputing.huawei.com"
GW = "/hidevlabgatewayservice/com.huawei.ipd.hicomputing.lab:hidevlabservice"
ENV = "2123632912856330240"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36")

sid = (SECRET / "webide_session.txt").read_text(encoding="utf-8").strip()
print("sid_len=%d  head=%s..." % (len(sid), sid[:12]))
cookie = sid if "=" in sid else "sessionId=" + sid
s = requests.Session()
s.headers.update({
    "User-Agent": UA, "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9",
    "Content-Type": "application/json;charset=UTF-8",
    "Origin": HOST, "Referer": HOST + "/web-ide-console?devEnvId=" + ENV,
    "Cookie": cookie,
})
url = HOST + GW + "/hidevlabservice/webIde/checkStatus/" + ENV
r = s.post(url, data="{}", timeout=30)
print("POST", url)
print("status", r.status_code)
print("body[:800]", r.text[:800])
if r.status_code == 200:
    try:
        j = r.json()
        print("code=", j.get("code"), "msg=", j.get("msg"))
        d = j.get("data") or {}
        print("data keys:", list(d.keys())[:12])
        u = d.get("ideRequestUrl")
        if u:
            print("ideRequestUrl[:200]", u[:200])
    except Exception as e:
        print("json err", e)
