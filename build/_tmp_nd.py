import io,sys
sys.stdout.reconfigure(encoding="utf-8")
t=io.open(r"ops\radius\v2158-us4-deep\NOTES.md",encoding="utf-8").read().split("\n")
hits=[i for i,l in enumerate(t,1) if l.startswith("#") or "深 2" in l or "刀 2" in l]
for i in hits[:26]: print(i, t[i-1][:120])
