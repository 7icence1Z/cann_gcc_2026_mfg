import re
L=open("tools/radius_ref.py",encoding="utf-8").read().splitlines()
out=[]
for i,l in enumerate(L[164:200],start=165): out.append("%4d| %s"%(i,l))
for i,l in enumerate(L[333:400],start=334): out.append("%4d| %s"%(i,l))
open("build/planner/_ref_api.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print("ok")
