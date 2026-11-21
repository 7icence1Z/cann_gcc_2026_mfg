import io
import re

t = io.open(r"build\devlab\f16mb\results\run.log", encoding="utf-8", errors="replace").read()
for ln in t.split("\n"):
    if not ln.startswith("RESULT "):
        continue
    d = dict(re.findall(r"([A-Za-z0-9]+)=(\S+)", ln))
    print("== %s %s  (n=%s m=%s d=%s fp16=%s r=%s)" % (d.get("ds"), d.get("rtag"),
          d.get("n"), d.get("m"), d.get("d"), d.get("fp16"), d.get("r")))
    A = float(d["medA"])
    for a in "AMNPQ":
        k = "med" + a
        if k in d:
            v = float(d[k])
            print("   %s med=%8.3f  r=%s  d=%+7.3f  hash=%s bad=%s n=%s" % (
                a, v, d.get("r" + a), v - A, d.get("h" + a), d.get("bad" + a), d.get("n" + a)))
