import json, subprocess, sys, time, pathlib, re, requests, os, signal
src = pathlib.Path("build/_devlab_agent.py").read_text(encoding="utf-8").replace("__TOKEN__", "selftest123")
tmp = pathlib.Path("build/_tmp_agent_run.py"); tmp.write_text(src, encoding="utf-8")
p = subprocess.Popen([sys.executable, "-B", str(tmp), "9599"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
ok=False
for i in range(40):
    time.sleep(0.25)
    try:
        r = requests.get("http://127.0.0.1:9599/ping", headers={"X-Tok":"selftest123"}, timeout=2)
        if r.status_code==200: ok=True; print("ping  ->", r.json()); break
    except Exception: pass
if not ok:
    print("FAILED to start"); print(p.stdout.read()[:2000]); p.kill(); sys.exit(1)
for hdr,label in (({"X-Tok":"wrong"},"bad token"),):
    r = requests.get("http://127.0.0.1:9599/ping", headers=hdr, timeout=3)
    print("%-10s -> %d %s" % (label, r.status_code, r.text[:60]))
r = requests.get("http://127.0.0.1:9599/sh", headers={"X-Tok":"selftest123"}, params={"cmd":"echo hello && echo err1 1>&2"}, timeout=20)
print("sh        ->", r.json())
r = requests.post("http://127.0.0.1:9599/run", headers={"X-Tok":"selftest123"}, json={"cmd":"echo from-post"}, timeout=20)
print("run       ->", r.json())
r = requests.post("http://127.0.0.1:9599/put", headers={"X-Tok":"selftest123"}, json={"path":"build/_tmp_put.txt","b64":"aGVsbG8td29ybGQ="}, timeout=20)
print("put       ->", r.json())
r = requests.get("http://127.0.0.1:9599/get", headers={"X-Tok":"selftest123"}, params={"path":"build/_tmp_put.txt"}, timeout=20)
import base64; print("get       ->", base64.b64decode(r.json()["b64"]).decode())
r = requests.get("http://127.0.0.1:9599/ls", headers={"X-Tok":"selftest123"}, params={"path":"build"}, timeout=20)
print("ls        ->", len(r.json().get("entries",[])), "entries")
p.kill()
print("KILLED ok")
os.remove(tmp) if tmp.exists() else None
try: os.remove("build/_tmp_put.txt")
except Exception: pass
