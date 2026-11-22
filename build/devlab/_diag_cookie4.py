# -*- coding: utf-8 -*-
"""第四次诊断：已确认「单发 sessionId（哪怕格式正确）⇒ 401 HTML」。
`.secret/webide_session.txt.bak`（11-21 12:28 的**已知可用**会话）证明正确格式是**四对**：
    sessionId=…; HWWAFSESTIME=…; HWWAFSESID=…; accessToken=…
本脚本：先让 WAF 自己发一对新 cookie，再分别叠上「用户刚给的 sessionId + 两个历史 accessToken」试。
哪个 200 就把它写回 `.secret/webide_session.txt`（`_devlab.py` 把整个文件当 Cookie 头用）。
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
sid = sid.split("sessionId=")[-1].split(";")[0].strip()

old_bak = (SECRET / "webide_session.txt.bak").read_text(encoding="utf-8")
tok_bak = ""
for part in old_bak.split(";"):
    if part.strip().startswith("accessToken="):
        tok_bak = part.strip().split("=", 1)[1]
import json
jar = json.loads((SECRET / "webide_cookies.json").read_text(encoding="utf-8"))
tok_jar = jar.get("accessToken", "")

url = HOST + GW + "/hidevlabservice/webIde/checkStatus/" + ENV
pre = HOST + "/web-ide-console?devEnvId=" + ENV
tokens = [("bak1121-1228", tok_bak), ("jar1120-1247", tok_jar), ("none", "")]
for tname, tok in tokens:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9"})
    s.get(pre, timeout=30)   # WAF 发新的一对
    waf = {k: s.cookies.get(k) for k in ("HWWAFSESID", "HWWAFSESTIME") if s.cookies.get(k)}
    parts = ["sessionId=%s" % sid]
    if tok:
        parts.append("accessToken=%s" % tok)
    for k, v in waf.items():
        parts.append("%s=%s" % (k, v))
    cookie = "; ".join(parts)
    s.headers.update({
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": HOST, "Referer": pre, "Cookie": cookie,
    })
    r = s.post(url, data="{}", timeout=30)
    ok = False
    try:
        j = r.json()
        d = j.get("data") or {}
        ok = bool(d.get("ideRequestUrl"))
        print("%-14s %d json code=%s msg=%s keys=%s IDEURL=%s"
              % (tname, r.status_code, j.get("code"), j.get("msg"), list(d.keys())[:6], ok))
        if ok:
            (SECRET / "ide_url.txt").write_text(d["ideRequestUrl"], encoding="utf-8")
            (SECRET / "webide_session.txt").write_text(cookie, encoding="utf-8", newline="")
            print("  >>> 写回 .secret/webide_session.txt（%d B）" % len(cookie))
    except Exception:
        print("%-14s %d html | %s" % (tname, r.status_code, (r.text or "")[:80].replace("\n", " ")))
