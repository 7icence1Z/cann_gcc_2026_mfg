# -*- coding: utf-8 -*-
"""第五次诊断：判定 401 是「cookie 不认」还是「envId 不对」。

PORTAL_STATE §3 记的是「先粘**一行** `sessionId=…`」⇒ 单行格式以前是好用的，
所以问题更可能是**容器换了 ⇒ devEnvId 变了**（HTML 标题正是「403 您无权访问」，语义=对这个 env 没权限）。
判别法：把 envId 换成明显不存在的值，看响应是否**同一种**。
  - 完全相同 ⇒ 403 与 envId 无关（是登录层）⇒ 缺 cookie 里的其它项；
  - 有差别   ⇒ envId 是变量 ⇒ 要先拿到当前 devEnvId。
同时顺带试几种常见头/名变体（`x-requested-with`、`Accept: application/json`、cookie 名大小写）。
"""
import hashlib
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
sid = sid.split("sessionId=")[-1].split(";")[0].strip()


def hit(env, cookie, extra=None, tag=""):
    s = requests.Session()
    h = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "zh-CN,zh;q=0.9"}
    s.headers.update(h)
    s.get(HOST + "/web-ide-console?devEnvId=" + env, timeout=30)
    waf = ["%s=%s" % (k, s.cookies.get(k)) for k in ("HWWAFSESID", "HWWAFSESTIME") if s.cookies.get(k)]
    ck = cookie if cookie.endswith(waf[0].split("=")[1]) else cookie + ("; " + "; ".join(waf) if waf else "")
    h2 = {"Content-Type": "application/json;charset=UTF-8", "Origin": HOST,
          "Referer": HOST + "/web-ide-console?devEnvId=" + env, "Cookie": ck}
    if extra:
        h2.update(extra)
    s.headers.update(h2)
    r = s.post(HOST + GW + "/hidevlabservice/webIde/checkStatus/" + env, data="{}", timeout=30)
    body = r.text or ""
    md5 = hashlib.md5(body.encode("utf-8", "replace")).hexdigest()[:10]
    title = ""
    low = body.lower()
    i = low.find("<title>")
    if i >= 0:
        title = body[i + 7:low.find("</title>", i)].strip()[:40]
    return r.status_code, md5, len(body), title, body[:0]


print("--- envId 敏感性（同一个 cookie） ---")
for env, tag in [(ENV, "真 envId"), ("2123632912856330000", "伪 envId"),
                 ("1", "伪 envId=1"), ("container_2124104725583421440_0", "容器 serverId 当 env")]:
    st, md5, n, title, _ = hit(env, "sessionId=%s" % sid)
    print("  %-34s %s %s len=%-5d %s" % (tag, st, md5, n, title))

print("--- 头变体（真 envId） ---")
variants = [
    ("x-requested-with", {"X-Requested-With": "XMLHttpRequest", "Accept": "application/json, text/plain, */*"}),
    ("accept-json", {"Accept": "application/json"}),
    ("x-client", {"X-Client": "web-ide", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Site": "same-origin"}),
]
for tag, extra in variants:
    st, md5, n, title, _ = hit(ENV, "sessionId=%s" % sid, extra)
    print("  %-20s %s %s len=%-5d %s" % (tag, st, md5, n, title))

print("--- cookie 名变体 ---")
for name in ["HIDEVLABSESSION", "sessionid", "HIDEVGW", "token"]:
    st, md5, n, title, _ = hit(ENV, "%s=%s" % (name, sid))
    print("  %-20s %s %s len=%-5d %s" % (name, st, md5, n, title))
