import sys, base64, json, pathlib, gzip, io
sys.path.insert(0, "build")
import _devlab
s, q = _devlab._session_and_query(); info=_devlab._info()
def put_bytes(data, path="/tmp/probe.bin"):
    url = "%s/proxy/%s/put?%s" % (_devlab.IDE, info["port"], q)
    r = s.post(url, headers={"X-Tok":info["token"],"Content-Type":"application/json"},
               data=json.dumps({"path":path,"b64":base64.b64encode(data).decode()}), timeout=60)
    return r.status_code
cases = [b"a || b", b"a ; b", b"uname -a", b"x && y", b"$(id)", b"`id`", b"echo hi", b"| cat"]
for c in cases:
    print("  %-14r -> %s" % (c, put_bytes(c)))
src = pathlib.Path("build/devlab/01_recon.sh").read_bytes()
buf = io.BytesIO()
with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz: gz.write(src)
gz_bytes = buf.getvalue()
print("\n  gzip(%d B) -> %s" % (len(gz_bytes), put_bytes(gz_bytes, "/tmp/recon.sh.gz")))
