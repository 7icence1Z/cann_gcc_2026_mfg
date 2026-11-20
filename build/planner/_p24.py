p="tools/experiment_plan.py"
s=open(p,encoding="utf-8").read()
s=s.replace("args.cell_tsv","args.cells_tsv")
open(p,"w",encoding="utf-8",newline="\n").write(s)
print("ok")
