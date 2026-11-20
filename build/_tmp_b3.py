import pathlib, requests
ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
sid = (ROOT/".secret"/"webide_session.txt").read_text(encoding="utf-8").strip()
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
HOST="https://hidevlab.huawei.com"; GW="/hidevlabgatewayservice/com.huawei.ipd.hicomputing.lab:hidevlabservice"; ENV="2123632912856330240"
s = requests.Session(); s.headers.update({"User-Agent":UA,"Accept":"*/*","Accept-Language":"zh-CN,zh;q=0.9","Content-Type":"application/json;charset=UTF-8","Origin":HOST,"Referer":HOST+"/web-ide-console?devEnvId="+ENV,"Cookie":sid})
ide = s.post(HOST+GW+"/hidevlabservice/webIde/checkStatus/"+ENV, data="{}", timeout=25).json()["data"]["ideRequestUrl"]
q = ide.split("?",1)[1]
IDE="https://online-sz01.hicomputing.huawei.com"
for port in ("9500","9501","9508"):
    for path in ("/","/health","/v1/models","/api/status"):
        u = "%s/proxy/%s%s%s" % (IDE, port, path, ("&"+q) if "?" in path else ("?"+q))
        try:
            rr = s.get(u, timeout=15)
            body = " ".join(rr.text.split())[:150]
            print("%-5s %-12s %d  ct=%-22s len=%-6d %s" % (port, path, rr.status_code, (rr.headers.get("content-type") or "")[:22], len(rr.text), body))
        except Exception as e:
            print("%-5s %-12s EXC %s" % (port, path, e))
    print()
