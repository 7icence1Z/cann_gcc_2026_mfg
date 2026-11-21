"""Proof-of-stream CPU model. No target GatherMask repeat-stride claim."""
import numpy as np

N = 2048
MASK = N - 1

def compact2(raw):
    # Abstract concatenated pick in ascending row then original j.
    return np.concatenate(tuple(np.flatnonzero(m).astype(np.int32)+(q<<11) for q,m in enumerate(raw)))

def baseline(raw, ids, start, remaining, ignore):
    h=[]; reads=0
    for q, row in enumerate(raw):
        acc=[]
        for j in np.flatnonzero(row):
            if len(acc)==remaining[q]:
                break
            reads+=1
            if not ignore or ids[q]!=start+j:
                acc.append(start+j)
        h.append(acc)
    return h,reads

def grouped(raw, ids, start, remaining, ignore):
    # Row 0 is the only row requiring a jump: exit as soon as row 1 fills.
    tags=compact2(raw)
    pos=0
    h=[[],[]]
    reads=0
    while pos<len(tags):
        tag=int(tags[pos]); reads+=1
        q=tag>>11
        if len(h[q])==remaining[q]:
            if q==1:
                break
            l,u=pos+1,len(tags)
            while l<u:
                mid=(l+u)//2
                reads+=1
                if tags[mid]<N:
                    l=mid+1
                else:
                    u=mid
            pos=l
            continue
        j=start+(tag&MASK)
        if not ignore or j!=ids[q]:
            h[q].append(j)
        pos+=1
    return h,reads,len(tags)

def main():
    rng=np.random.default_rng(713322)
    seen=0
    print("fixture old_index_reads new_index_reads eligible_gathers compact_retained")
    for kind in ("empty","only_second","edge","sparse","dense","alternating","all"):
        work=np.zeros(4,dtype=int)
        for _ in range(256):
            ids=(int(rng.integers(0,4096)),int(rng.integers(0,4096)))
            if kind=="empty":
                raw=rng.random((2,N))<0
            elif kind=="only_second":
                raw=rng.random((2,N))<.03;raw[0,:]=False
            elif kind=="edge":
                raw=rng.random((2,N))<0;raw[:,[0,31,32,63,64,2047]]=True
            elif kind=="alternating":
                raw=rng.random((2,N))<.7;raw[:,::2]=False
            else:
                raw=rng.random((2,N))<{"sparse":.014,"dense":.75,"all":1.}[kind]
            for start in (0,N):
                for remain in ((1,1),(7,64),(64,64)):
                    for ignore in (True,False):
                        exp, a=baseline(raw,ids,start,remain,ignore)
                        got, b,c=grouped(raw,ids,start,remain,ignore)
                        assert exp==got
                        for mode in (exp,got):
                            # Each arm materializes both rows and all padding.
                            buf=np.full((2,2,max(remain)), -1,dtype=np.int64)
                            for q in (0,1):
                                buf[0,q,:len(mode[q])]=ids[q];buf[1,q,:len(mode[q])]=mode[q]
                            if mode is exp:
                                E=buf
                            else:
                                assert np.array_equal(E,buf)
                        seen+=1
                        work += (a,b,2,c)
        print(kind,*work)
    print(f"PASS {seen} paired tiles, exact two-row bytes and first K")
if __name__=="__main__":
    main()
