import io,sys
sys.stdout.reconfigure(encoding="utf-8")
t=io.open("ops/radius/v2154-us4-turbo/NOTES.md",encoding="utf-8").read().split("\n")
for i,l in enumerate(t,1):
    if l.startswith("##") or l.startswith("###"): print(i,l[:90])
