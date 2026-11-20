import io, os, shutil
from pathlib import Path
p = "tools/radius_hostsim.py"
t = io.open(p, encoding="utf-8").read()
if "G_CAPR" not in t:
    old = "static const int G_SEG = __G_SEG__;"
    assert t.count(old) == 1
    t = t.replace(old, "static const int64_t G_CAPR = __G_CAPR__;   // [v128+] \u586b\u5145\u7387\u5206\u5b50/1000\n" + old, 1)
    old = "    int64_t v = (K * 456 + 500) / 1000;"
    assert t.count(old) == 1
    t = t.replace(old, "    int64_t v = (K * G_CAPR + 500) / 1000;", 1)
    old = "                    .replace('__G_POLICY__', str(pol_val))"
    assert t.count(old) == 1
    t = t.replace(old, old + "\n                    .replace('__G_CAPR__', str(os.environ.get('RADIUS_CAPR', '456')))", 1)
    io.open(p, "w", encoding="utf-8", newline="\n").write(t)
    print("ref \u53c2\u6570\u5316 ok", os.path.getsize(p))
else:
    print("already")
