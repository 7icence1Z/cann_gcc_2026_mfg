import pathlib, difflib, re
base = pathlib.Path(r"D:\cann_gcc_2026_mfg\ops\radius")
def load(pkg): return (base/pkg/"op_kernel"/"radius.cpp").read_text(encoding="utf-8").split("\n")
def depths(L):
    d=0; out=[]
    for l in L:
        out.append(d); s=l.split('//')[0]; d += s.count('{') - s.count('}')
    return out
FUNC=[(1238,9999,'FPGATE_LAND shim (仅本地 g++ #if)'),(1252,1680,'RadiusTile4Scan'),(1681,2288,'RadiusCellUB / Cell*'),
      (2289,2925,'RadiusSmallDirect'),(2926,3332,'RadiusUbDirect'),(3333,3451,'RadiusRunRange(路由)'),(3452,4026,'RadiusCsrUB'),
      (4027,5560,'RadiusGlobalCSR'),(5561,9999,'Process/entry')]
def fname(ln):
    for a,b,n in FUNC:
        if a<=ln<=b: return n
    return '?<1200'
la,lb=load('v2202-c5-cidfold'),load('v2474-t4tab')
Da=depths(la)
tot_add=tot_del=0; rows=[]
lines=difflib.unified_diff(la,lb,lineterm="",n=0)
cur=None
for h in lines:
    m=re.match(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)',h)
    if m:
        if cur: rows.append(cur)
        cur=[int(m.group(1)),int(m.group(2) or 1),int(m.group(3)),int(m.group(4) or 1),0,0]
        i=min(cur[0]-1,len(la)-1)
        while i>0 and Da[i]>1: i-=1
        cur.append(i+1); cur.append(fname(i+1))
        continue
    if cur is None: continue
    if h.startswith('+') and not h.startswith('+++'): cur[4]+=1; tot_add+=1
    elif h.startswith('-') and not h.startswith('---'): cur[5]+=1; tot_del+=1
if cur: rows.append(cur)
print(f"total hunks={len(rows)} +{tot_add}/-{tot_del}")
for r in rows:
    print(f"vL{r[0]:>5}  +{r[4]:<3} -{r[5]:<3}  ->  {r[7]}   (def@{r[6]})")
