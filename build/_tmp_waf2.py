import sys, base64, json
sys.path.insert(0, "build")
import _devlab
s, q = _devlab._session_and_query()
info = _devlab._info()
def raw(path, method="POST", payload=None, timeout=60):
    url = "%s/proxy/%s%s%s%s" % (_devlab.IDE, info["port"], path, "&" if "?" in path else "?", q)
    h = {"X-Tok": info["token"], "Content-Type": "application/json"}
    if method=="GET": r = s.get(url, headers=h, timeout=timeout)
    else: r = s.post(url, headers=h, data=json.dumps(payload), timeout=timeout)
    return r
tests = [
  ("tiny -> /tmp/t1.txt",        "/put", {"path":"/tmp/t1.txt","b64":base64.b64encode(b"hi").decode()}),
  ("tiny -> /tmp/dsh/run/t1.sh", "/put", {"path":"/tmp/dsh/run/t1.sh","b64":base64.b64encode(b"hi").decode()}),
  ("200B -> /tmp/t2.txt",        "/put", {"path":"/tmp/t2.txt","b64":base64.b64encode(b"x"*200).decode()}),
  ("2KB  -> /tmp/t3.txt",        "/put", {"path":"/tmp/t3.txt","b64":base64.b64encode(b"y"*2000).decode()}),
  ("6KB  -> /tmp/t4.txt",        "/put", {"path":"/tmp/t4.txt","b64":base64.b64encode(b"z"*6000).decode()}),
  ("run: bash /tmp/t1.txt",      "/run", {"cmd":"bash /tmp/t1.txt","timeout":20}),
  ("run: bash /tmp/dsh/run/t1.sh","/run", {"cmd":"bash /tmp/dsh/run/t1.sh","timeout":20}),
]
for label, path, payload in tests:
    try:
        r = raw(path, payload=payload)
        tag = "OK" if r.status_code==200 else "BLOCKED(%d)"%r.status_code
        print("  %-32s %-10s %s" % (label, tag, r.text[:80].replace("\n"," ")))
    except Exception as e:
        print("  %-32s EXC %s" % (label, str(e)[:70]))
