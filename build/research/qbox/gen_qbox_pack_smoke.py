"""Generate a D2 multi-plane GatherMask 910B3 developer-lab gate (never Judge).

Copy this file next to gen_bitmap_u16.py (same branch directory). Extract the
base r4_03_packprobe.sh pinned in that generator. Then:
  python3 -B gen_qbox_pack_smoke.py <base> <output.sh>
  bash -n <output.sh>
Only run output.sh on an authorized isolated device. Checks byte-index order,
two coordinate planes' raw bits, mask counts, and separate UB tail canaries.
It tests a prebuilt bitmap, not bounding arithmetic or final Radius output.
"""
import hashlib
import pathlib
import sys
import gen_bitmap_u16 as base

KERNEL = """    // Mode 23: independent D2 stable compaction control.
    if (mode == 23u) {
        constexpr uint32_t W=2048u, STR=4u+3u*W, GUARD=8u, SP=(W+GUARD)*4u;
        constexpr int32_t SENT=0x54321987;
        if (NB!=W || m*kk<5u*STR) { return; }
        LocalTensor<uint32_t> mask(TPosition::VECCALC, oM8, W/32u);
        LocalTensor<int32_t> a(TPosition::VECCALC, oQPC, W+GUARD);
        LocalTensor<int32_t> b(TPosition::VECCALC, oQPC+SP, W+GUARD);
        LocalTensor<int32_t> je(TPosition::VECCALC, oQPC+2u*SP, W+GUARD);
        auto v0=c0.ReinterpretCast<int32_t>();
        auto v1=c1.ReinterpretCast<int32_t>();
        for (uint32_t j=0;j<W;++j) {
            v0.SetValue(j,j==0u?(-2147483647-1):(int32_t)(0x3f800000u + j*29u));
            v1.SetValue(j,j==0u?0:-(int32_t)(0x3e000000u + j*11u));
            ixb.SetValue(j,(int32_t)(j*8u));
        }
        for (uint32_t k=0;k<5u;++k) {
            const uint32_t nvu=(k==1u)?2047u:((k==2u||k==3u)?129u:W);
            for(uint32_t w=0;w<W/32u;++w) {
                uint32_t bits=0;
                for(uint32_t e=0;e<32u;++e) {
                    uint32_t j=w*32u+e;
                    // Set the padding bits too: the real count must clip the tail.
                    bool choose=(j>=nvu)||(k==0u)||
                      (k==1u && ((j*23u+17u)%59u)<17u)||
                      (k==2u && (j==0u||j==31u||j==32u||j==63u||
                                j==64u||j==127u||j==128u))||
                      (k==4u && j==2047u);
                    if(choose) bits|=1u<<e;
                }
                mask.SetValue(w,bits);
            }
            for(uint32_t j=W;j<W+GUARD;++j){
                a.SetValue(j,SENT);b.SetValue(j,SENT);je.SetValue(j,SENT);
            }
            PipeBarrier<PIPE_ALL>();
            uint64_t ca=0,cb=0,cj=0;
            GatherMask(je,ixb,mask,true,nvu,GatherMaskParams{1,1,0,0},cj);
            PipeBarrier<PIPE_V>();
            GatherMask(a,v0,mask,true,nvu,GatherMaskParams{1,1,0,0},ca);
            PipeBarrier<PIPE_V>();
            GatherMask(b,v1,mask,true,nvu,GatherMaskParams{1,1,0,0},cb);
            PipeBarrier<PIPE_ALL>();
            int32_t guards=1;
            for(uint32_t j=W;j<W+GUARD;++j)
                if(a.GetValue(j)!=SENT||b.GetValue(j)!=SENT||je.GetValue(j)!=SENT) guards=0;
            const uint32_t at=k*STR;
            p0[at]=(int64_t)cj;p1[at]=(int32_t)cj;
            p0[at+1u]=(int64_t)ca;p1[at+1u]=(int32_t)ca;
            p0[at+2u]=(int64_t)cb;p1[at+2u]=(int32_t)cb;
            p0[at+3u]=guards;p1[at+3u]=guards;
            for(uint32_t j=0;j<W;++j){
                const int32_t aa=j<ca?a.GetValue(j):0;
                const int32_t bb=j<cb?b.GetValue(j):0;
                const int32_t jj=j<cj?je.GetValue(j):-1;
                p0[at+4u+j]=(int64_t)jj;p1[at+4u+j]=jj;
                p0[at+4u+W+j]=(int64_t)aa;p1[at+4u+W+j]=aa;
                p0[at+4u+2u*W+j]=(int64_t)bb;p1[at+4u+2u*W+j]=bb;
            }
            PipeBarrier<PIPE_ALL>();
        }
        return;
    }

"""
DATA = r"""import sys,pathlib,struct
H=pathlib.Path(sys.argv[1])
W=2048
m=481
H.joinpath("x.bin").write_bytes(bytes(W*2*4))
H.joinpath("q.bin").write_bytes(bytes(m*2*4))
H.joinpath("meta.txt").write_text(f"{m} 64 2048 1\n")
rows=[list(range(W)),[j for j in range(2047) if (j*23+17)%59<17],[0,31,32,63,64,127,128],[],[2047]]
data=[]
for row in rows:
    n=len(row)
    data.extend([n,n,n,1])
    data.extend([j*8 for j in row]+[-1]*(W-n))
    data.extend([(-2147483648 if j==0 else 0x3f800000+j*29) for j in row]+[0]*(W-n))
    data.extend([(0 if j==0 else -(0x3e000000+j*11)) for j in row]+[0]*(W-n))
H.joinpath("qbox_ref.bin").write_bytes(struct.pack("<"+"q"*len(data),*data))
print("QBOX_EXPECT_COUNTS",[len(r) for r in rows])
"""
CHECK = base.CHECK.replace("bitmap_ref.bin","qbox_ref.bin").replace("2049","6148").replace(
    "BITMAP_FAIL","QBOX_PACK_FAIL").replace("BITMAP_BITEXACT","QBOX_PACK_BITEXACT").replace(
    "4098","12296").replace("6147","18444").replace("8196","24592")

def generate(src):
    # Override the previous generator's driver and mode, retaining pinned stage safety.
    base.KERNEL=KERNEL
    base.DATA=DATA
    base.CHECK=CHECK
    s=base.generate(src)
    return base.one(s,"    const uint32_t ubEnd = cur;","    const uint32_t oQPC = cur; cur += 3u*(2048u+8u)*4u;\n    const uint32_t ubEnd=cur;")

if __name__=="__main__":
    if len(sys.argv)!=3:raise SystemExit(__doc__)
    raw=pathlib.Path(sys.argv[1]).read_bytes()
    if hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=base.SHA:
        raise SystemExit("base Git blob mismatch")
    pathlib.Path(sys.argv[2]).write_text(generate(raw.decode()),encoding="utf-8")
