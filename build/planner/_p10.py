L=open("tools/radius_ref.py",encoding="utf-8").read().splitlines()
out=[]
for i,l in enumerate(L[399:530],start=400): out.append("%4d| %s"%(i,l))
open("build/planner/_ref_api2.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print("ok")
