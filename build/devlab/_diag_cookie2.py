# -*- coding: utf-8 -*-
"""WAF 挡住的是**缺 cookie**，不是 cookie 过期：单发 `sessionId` 只拿到 HTML「403 您无权访问」。
`.secret/webide_cookies.json` 里还有 `accessToken` + WAF 那对（`HWWAFSESID`/`HWWAFSESTIME`）。
本脚本把候选组合逐个试一遍，打印 status + body 头，**哪个通就用哪个**。
"""
import json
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
jar = json.loads((SECRET / "webide_cookies.json").read_text(encoding="utf-8"))
waf = {k: v for k, v in jar.items() if k.startswith("HWWAF")}
tok = jar.get("accessToken", "")

cands = [
    ("sessionId", "sessionId=%s" % sid),
    ("sessionId+accessToken", "sessionId=%s; accessToken=%s" % (sid, tok)),
    ("sessionId+WAF", "sessionId=%s; %s" % (sid, "; ".join("%s=%s" % (k, v) for k, v in waf.items()))),
    ("sessionId+accessToken+WAF",
     "sessionId=%s; accessToken=%s; %s" % (sid, tok, "; ".join("%s=%s" % (k, v) for k, v in waf.items()))),
    ("accessToken only", "accessToken=%s" % tok),
]

url = HOST + GW + "/hidevlabservice/webIde/checkStatus/" + ENV
for name, cookie in cands:
    s = requests.Session()
    s.headers.update({
        "User-Agent": UA, "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": HOST, "Referer": HOST + "/web-ide-console?devEnvId=" + ENV,
        "Cookie": cookie,
    })
    try:
        r = s.post(url, data="{}", timeout=30)
    except Exception as e:
        print("%-26s EXC %s" % (name, e))
        continue
    body = r.text or ""
    head = body[:120].replace("\n", " ")
    j = None
    try:
        j = r.json()
    except Exception:
        pass
    tag = "json" if j is not None else "html"
    extra = ""
    if j is not None:
        d = j.get("data") or {}
        extra = " code=%s msg=%s data_keys=%s" % (j.get("code"), j.get("msg"), list(d.keys())[:6])
        if d.get("ideRequestUrl"):
            extra += " IDEURL=YES"
    print("%-26s %3d %-4s%s | %s" % (name, r.status_code, tag, extra, head[:90]))
