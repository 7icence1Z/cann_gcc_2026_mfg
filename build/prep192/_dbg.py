import collections, os
for f in ("build/prep192/dump_v115.txt","build/prep192/dump_v192.txt"):
    print("==", f, os.path.getsize(f) if os.path.exists(f) else "MISSING")
    t=open(f,encoding="utf-8").read().splitlines()
    print("  total lines:", len(t), " last:", repr(t[-1][:80]))
    lines=[l for l in t if l.startswith("R ")]
    bn=collections.Counter()
    tags=collections.Counter()
    ck=collections.Counter()
    for l in lines:
        parts=l.split()
        tags[parts[1]]+=1
        kv={}
        for p in parts[2:]:
            k,_,v=p.partition("="); kv[k]=v
        bn[kv.get("bn")]+=1
        ck[tuple(kv.get(k2) for k2 in ("D","K","r","ign","fp16","N","M","bx","by"))]+=1
    print("  bn:", dict(bn))
    print("  tags:", dict(tags))
    print("  unique ck:", len(ck), " dup:", sum(1 for v in ck.values() if v>1))
