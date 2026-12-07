import io,sys,difflib
sys.stdout.reconfigure(encoding="utf-8")
a=io.open("ops/radius/v2136-c2-thin-unlock/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
b=io.open("ops/radius/v2154-us4-turbo/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
d=list(difflib.unified_diff(a,b,"v2136","v2154",lineterm="",n=1))
print("diff lines =",len(d))
add=[l for l in d if l.startswith("+") and not l.startswith("+++")]
rem=[l for l in d if l.startswith("-") and not l.startswith("---")]
print("added=%d removed=%d"%(len(add),len(rem)))
# 按 hunk 里出现的 @@ 头统计
import re
hunks=[l for l in d if l.startswith("@@")]
print("hunks=",len(hunks))
print("\n".join(hunks))
