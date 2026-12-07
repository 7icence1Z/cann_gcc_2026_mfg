import difflib
a=open(r"ops/radius/v2202-c5-cidfold/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
b=open(r"ops/radius/v2207-us4-pubmin/op_kernel/radius.cpp",encoding="utf-8").read().split("\n")
sm=difflib.SequenceMatcher(None,a,b,autojunk=False)
out=[]
for tag,i1,i2,j1,j2 in sm.get_opcodes():
    if tag!="equal":
        out.append(f"--- {tag} a[{i1+1}:{i2}] b[{j1+1}:{j2}]")
        out += ["  - "+l for l in a[i1:i2]]
        out += ["  + "+l for l in b[j1:j2]]
open(r"build/_tmp_diff.txt","w",encoding="utf-8",newline="\n").write("\n".join(out))
print("hunks written", len(out))
