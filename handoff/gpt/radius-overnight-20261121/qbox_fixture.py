"""Generate bitwise orientation/tail controls for shared GatherMask packing.
Usage: python3 -B qbox_fixture.py fixture.json
Words are little-endian uint32; same original byte index encoding as v431.
"""
import json,struct,sys
CASES=(129,2047,2048)
SHAPES=(2,3)
def fbits(x):
    return struct.unpack("<I",struct.pack("<f",x))[0]

def case(d,n,ids):
    pad=(n+63)//64*64
    assert ids==sorted(set(ids)) and all(0<=j<n for j in ids)
    planes=[[fbits((j+1)*(1 if c%2 else -1)/32.0+c) for j in range(pad)] for c in range(d)]
    for c in range(d):
        planes[c][0]=0x80000000 if c%2 else 0
        planes[c][1]=0x3f800001
    words=[0]*(pad//32)
    for j in ids:words[j//32]|=1<<(j%32)
    return dict(d=d,nvu=n,al=pad,mask_u32=words,planes_u32=planes,
                src_original_byte_index=[j*4*d for j in range(pad)],expected_count=len(ids),
                expected_planes_u32=[[a[j] for j in ids] for a in planes],
                expected_byte_index=[j*4*d for j in ids])

def main(path):
    rows=[]
    for d in SHAPES:
        for n in CASES:
            seams=sorted({p for p in (0,1,31,32,63,64,127,128,n-1) if p<n})
            for k in (0,1,7,8,9):
                rows.append(case(d,n,seams[:k]))
            rows.append(case(d,n,list(range(n))))
            rows.append(case(d,n,[j for j in range(n) if (j*23+17)%59<17]))
    assert all(sum(w.bit_count() for w in x["mask_u32"])==x["expected_count"] for x in rows)
    with open(path,"w",encoding="utf-8") as out:json.dump(rows,out,separators=(",",":"))
    print(f"{len(rows)} compacted-plane/tail controls")
if __name__=="__main__":main(sys.argv[1])
