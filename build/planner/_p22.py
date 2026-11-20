p="tools/experiment_plan.py"
s=open(p,encoding="utf-8").read()
n=s.count("args.cells)")
s=s.replace("args.cells)","args.cell)")
open(p,"w",encoding="utf-8",newline="\n").write(s)
print("replaced",n)
