import io,re
P=r"build\fire_pkg.py"
s=io.open(P,encoding="utf-8",newline="").read()
L=s.split("\n")
for i,l in enumerate(L,1):
    if re.search(r'(^|\s)(argv|sys\.argv|--now|--check|--dry|--gates|PKG\s*=)', l):
        print("%4d %s"%(i,l.rstrip()[:150]))
