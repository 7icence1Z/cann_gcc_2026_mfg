import re
p = "build/v2196_verify.py"
t = open(p, encoding="utf-8").read()
print("lines", t.count("\n"))
for i, l in enumerate(t.split("\n"), 1):
    if re.match(r"^(def |CASES|PKG|PAR|SRC|BASE|KD|OUTD|K_NEW|FILES4|PAR_MD5|LIMIT4|QUICK|KEEP|spec|v74|ab )", l):
        print(i, l[:130])
m = re.search(r"(?ms)^CASES\w*\s*=\s*\[.*?^\]", t)
print("--------- CASES")
if m: print(m.group(0))
