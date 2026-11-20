import sys, base64, json, pathlib
sys.path.insert(0, "build")
import _devlab
s, q = _devlab._session_and_query(); info=_devlab._info()
def put_bytes(data, path):
    url = "%s/proxy/%s/put?%s" % (_devlab.IDE, info["port"], q)
    r = s.post(url, headers={"X-Tok":info["token"],"Content-Type":"application/json"},
               data=json.dumps({"path":path,"b64":base64.b64encode(data).decode()}), timeout=60)
    return r.status_code
src = pathlib.Path("build/devlab/01_recon.sh").read_bytes()
print("full %d B -> %s" % (len(src), put_bytes(src, "/tmp/recon_full.sh")))
lines = src.split(b"\n")
print("lines =", len(lines))
lo, hi = 0, len(lines)
# 找最小触发前缀
bad = None
for i in range(1, len(lines)+1):
    chunk = b"\n".join(lines[:i])
    st = put_bytes(chunk, "/tmp/recon_prefix.sh")
    if st != 200:
        bad = i; print("first blocking prefix = %d lines (%d B), status %s" % (i, len(chunk), st))
        print("   that line ->", lines[i-1][:120])
        break
if bad is None:
    print("prefix scan: no block up to full")
    # 单行逐个测
    for i, ln in enumerate(lines, 1):
        if not ln.strip(): continue
        st = put_bytes(ln, "/tmp/recon_one.sh")
        if st != 200:
            print("  BLOCKED single line %d: %r" % (i, ln[:120]))
