import os,re
rows=[l.rstrip("\n").split("\t") for l in open("build/shotlog.tsv",encoding="utf-8") if l.strip() and not l.startswith("#")]
seen=[]
for r in rows:
    if r[1] not in seen: seen.append(r[1])
pat_seg=re.compile(r"(args_\.seg|\.seg\s*=)")
pat_ign=re.compile(r"ignSame")
pat_win=re.compile(r"(\bxb\s*=|\bxe\s*=|\byb\s*=|px\[|py\[|a\.n\b|td\.n\b)")
pat_o1=re.compile(r"(o1\s*\[|\[o1\]|out\[1|o1\s*\+|xj0|xframe|jj0)")
out=[]
for v in seen:
    d=os.path.join("ops/radius",v)
    files=[]
    for sub in ("op_host","op_kernel"):
        p=os.path.join(d,sub)
        if os.path.isdir(p):
            for f in sorted(os.listdir(p)):
                if f.endswith((".cpp",".h")): files.append(os.path.join(p,f))
    out.append("="*8+" "+v)
    if not files: out.append("  (no sources)"); continue
    for f in files:
        try: lines=open(f,encoding="utf-8",errors="replace").read().splitlines()
        except OSError: continue
        tag=os.path.basename(f)
        for i,l in enumerate(lines):
            s=l.strip()
            if pat_seg.search(l) and "=" in s:
                out.append("  %s:%d SEG  %s"%(tag,i+1,s[:120]))
            elif pat_ign.search(l) and "=" in s and "ignSame" in s.split("=")[0]:
                out.append("  %s:%d IGN  %s"%(tag,i+1,s[:120]))
        if tag.endswith("radius.cpp"):
            for i,l in enumerate(lines):
                s=l.strip()
                if pat_win.search(l) and ("=" in s) and ("xb" in s or "xe" in s or "yb" in s or "py[" in s or "px[" in s):
                    out.append("  %s:%d WIN  %s"%(tag,i+1,s[:120]))
                if pat_o1.search(l):
                    out.append("  %s:%d O1   %s"%(tag,i+1,s[:120]))
open("build/planner/_src.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print(len(out))
