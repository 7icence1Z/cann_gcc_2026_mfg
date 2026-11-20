import pathlib, requests
ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
sid = (ROOT/".secret"/"webide_session.txt").read_text(encoding="utf-8").strip()
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
HOST="https://hidevlab.huawei.com"; GW="/hidevlabgatewayservice/com.huawei.ipd.hicomputing.lab:hidevlabservice"; ENV="2123632912856330240"
s = requests.Session(); s.headers.update({"User-Agent":UA,"Accept":"*/*","Content-Type":"application/json;charset=UTF-8","Origin":HOST,"Referer":HOST+"/web-ide-console?devEnvId="+ENV,"Cookie":sid})
ide = s.post(HOST+GW+"/hidevlabservice/webIde/checkStatus/"+ENV, data="{}", timeout=25).json()["data"]["ideRequestUrl"]
q = ide.split("?",1)[1]
IDE="https://online-sz01.hicomputing.huawei.com"
print("=== 任意端口是否可代理（未监听端口应 502）===")
for p in ("9502","9503","9600","8080","3000","22","80"):
    try:
        rr=s.get("%s/proxy/%s/?%s"%(IDE,p,q), timeout=12)
        print("  %-6s %d  ct=%-18s len=%-5d %s"%(p, rr.status_code, (rr.headers.get("content-type") or "")[:18], len(rr.text), " ".join(rr.text.split())[:60]))
    except Exception as e:
        print("  %-6s EXC %s"%(p,e))
print("\n=== 9500 node_exporter /metrics 关键词 ===")
m = s.get("%s/proxy/9500/metrics?%s"%(IDE,q), timeout=20).text
for k in ("node_uname_info","node_cpu_seconds_total{cpu=\"0\"","node_memory_MemTotal_bytes","node_filesystem_size_bytes{device")[:3]:
    for line in m.split("\n"):
        if line.startswith(k):
            print("  "+line[:160]); break
print("  metrics 总行数 = %d" % m.count("\n"))
