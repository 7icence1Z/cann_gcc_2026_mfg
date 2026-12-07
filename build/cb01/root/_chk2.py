import io,re
p=r"build/cb01/root/WHYNOT15.md"
L=io.open(p,encoding="utf-8",newline="").read().split("\n")
bad=[]
for i,s in enumerate(L):
    # count bold spans; flag lines with odd ** count or nested pattern
    c=s.count("**")
    if c%2: bad.append((i+1,"odd",s[:80]))
    for m in re.finditer(r"\*\*[^*]*\*\*[^*]*\*\*", s):
        pass
print("odd-** lines:", bad if bad else "none")
print("total ** =", sum(s.count("**") for s in L))
