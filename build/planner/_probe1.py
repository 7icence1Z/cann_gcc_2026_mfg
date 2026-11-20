import os,re,glob
rows=[l.rstrip("\n").split("\t") for l in open("build/shotlog.tsv",encoding="utf-8") if l.strip() and not l.startswith("#")]
print(len(rows))
vs=[r[1] for r in rows]
print(vs)
# NOTES existence
for v in vs:
    p=os.path.join("ops/radius",v,"NOTES.md")
    print(v, "NOTES" if os.path.exists(p) else "NO-NOTES", (os.path.getsize(p) if os.path.exists(p) else 0))
