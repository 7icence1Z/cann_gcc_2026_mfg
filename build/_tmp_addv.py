import io,difflib,sys,re
sys.stdout.reconfigure(encoding="utf-8")
a=io.open("ops/radius/v2154-us4-turbo/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
b=io.open("ops/radius/v2158-us4-deep/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
add=[l for l in difflib.unified_diff(a,b,lineterm="",n=0) if l.startswith("+") and not l.startswith("+++")]
print("added lines:",len(add))
for l in add:
    if re.search(r"\b(Adds|Duplicate|GatherMask|Gather|Mins|Or|Cast|DataCopyPad)\s*\(", l):
        print("  |"+l[1:].rstrip())
