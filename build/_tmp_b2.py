import pathlib, requests, sys
ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
sid = (ROOT/".secret"/"webide_session.txt").read_text(encoding="utf-8").strip()
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
HOST="https://hidevlab.huawei.com"; GW="/hidevlabgatewayservice/com.huawei.ipd.hicomputing.lab:hidevlabservice"; ENV="2123632912856330240"
s = requests.Session(); s.headers.update({"User-Agent":UA,"Accept":"application/json, text/plain, */*","Accept-Language":"zh-CN,zh;q=0.9","Content-Type":"application/json;charset=UTF-8","Origin":HOST,"Referer":HOST+"/web-ide-console?devEnvId="+ENV,"Cookie":sid})
info = s.post(HOST+GW+"/hidevlabservice/webIde/checkStatus/"+ENV, data="{}", timeout=25).json()["data"]
ide = info["ideRequestUrl"]; s.get(ide, timeout=30)
q = ide.split("?",1)[1]
IDE="https://online-sz01.hicomputing.huawei.com"; COMMIT="871f1d904834ee78db1c4585e2f14f65c119374a"
tests=[("static+query","/stable-%s/static/out/vs/workbench/api/worker/extensionHostWorkerMain.js?%s"%(COMMIT,q)),
       ("favicon+query","/favicon.ico?%s"%q),
       ("proxy9500+query","/proxy/9500/?%s"%q),
       ("root+query","/?%s"%q),
       ("root+nothing","/")]
for label,path in tests:
    try:
        rr=s.get(IDE+path, timeout=20)
        print("  %-16s %d  ct=%-20s len=%d  %s"%(label, rr.status_code, (rr.headers.get("content-type") or "")[:20], len(rr.text), " ".join(rr.text.split())[:70]))
    except Exception as e:
        print("  %-16s EXC %s"%(label,e))
