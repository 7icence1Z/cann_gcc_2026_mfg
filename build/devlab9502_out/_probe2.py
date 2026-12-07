import requests, pathlib
s = requests.Session(); s.trust_env=False
s.headers.update({"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36","Accept":"*/*","Cookie":pathlib.Path("build/devlab9502_out/.cookie").read_text()})
r = s.get("https://online-sz01.hicomputing.huawei.com/proxy/9502/ping", timeout=30, allow_redirects=False)
print(r.status_code)
for k,v in r.headers.items(): print(k, ":", v)
print("-----")
t = r.text
import re
m = re.search(r"<title>(.*?)</title>", t, re.S)
print("TITLE:", m.group(1) if m else None)
m2 = re.search(r"(无权访问|登录|session|expire|过期)", t)
print("HINT:", m2.group(1) if m2 else None)
print(len(t))
