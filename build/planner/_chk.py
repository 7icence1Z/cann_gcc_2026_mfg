import glob,os
bad=[]
for p in ["build/planner/README.md","tools/semlib.py","tools/experiment_plan.py","build/semantics_cells.tsv"]+glob.glob("build/planner/_*.txt"):
    if not os.path.exists(p): continue
    b=open(p,"rb").read()
    n=b.count(b"\r\n")
    if n: bad.append((p,n))
    print("%-46s bytes=%7d crlf=%d lf=%d" % (p,len(b),n,b.count(b"\n")))
print("CRLF-BAD:",bad)
