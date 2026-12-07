import io,sys,difflib
sys.stdout.reconfigure(encoding="utf-8")
a=io.open("ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
b=io.open("ops/radius/v2154-us4-turbo/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
d=list(difflib.unified_diff(a,b,"2136","2154",lineterm="",n=0))
for l in d:
    if l.startswith("@@") or l.startswith("---") or l.startswith("+++"):
        print(l); continue
    t=l.rstrip()
    if t.lstrip()[1:3]=="//" or t.lstrip("+-").lstrip().startswith("//"):
        print(t[:96]+(" …" if len(t)>96 else ""))
    else:
        print(t[:120])
