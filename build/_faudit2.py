import re
p=r"D:\cann_gcc_2026_mfg\FACTS.md"
t=open(p,encoding="utf-8").read()
lines=t.split("\n")
print("=== §64 headings ===")
for i,l in enumerate(lines,1):
    if re.match(r"^#+\s*§?64(\.|$|\s)", l): print(i,"|",l[:110])
print("=== owed strike targets ===")
for pat,label in [(r"36\.86","h(c4)=36.86"),(r"52\s?028","m(c6)=52028"),(r"4159","c3 4159"),(r"§47\.3|§47\.3","§47.3")]:
    hits=[(i,l) for i,l in enumerate(lines,1) if re.search(pat,l)]
    print(f"[{label}] {len(hits)} hit(s)")
    for i,l in hits[:6]: print("   ",i,"|",l[:150])
print("=== top banner? first 12 lines ===")
for i,l in enumerate(lines[:12],1): print(i,"|",l[:130])
