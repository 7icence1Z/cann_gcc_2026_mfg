template<bool FP16>
__aicore__ inline bool RadiusAxisPages(const RadiusCoreArgs &a,int64_t q0,int64_t q1,
                                        int64_t a0,int64_t b0,int64_t a1,int64_t b1) {
    if (a.seg || a.n<512 || a.n>8192 || a.m<512 || a.k<8 || a.k>64 || (a.k&7) ||
        q1<=q0 || a0 || a1 || b0<a.m*a.k || b1<a.m*a.k ||
        (reinterpret_cast<uint64_t>(a.o0)&63) || !(a.r>0 && a.r2>=1.17549435e-38f &&
        a.r2<=3.40282346e38f)) { return false; }
    float low[2],high[2],cut[2][9];
    for (int j=0;j<16;++j) {
        float x,y,z;
        RadiusLoadPoint<2,FP16>(a.y,j*(a.m-1)/15,x,y,z);
        float p[2]={x,y};
        for (int d=0;d<2;++d) {
            if (!(p[d]>=-1e30f && p[d]<=1e30f)) { return false; }
            if (!j || p[d]<low[d]) { low[d]=p[d]; }
            if (!j || p[d]>high[d]) { high[d]=p[d]; }
        }
    }
    for (int d=0;d<2;++d) {
        float span=high[d]-low[d];
        if (!(span>8*a.r)) { return false; }
        for (int j=1;j<8;++j) { cut[d][j]=low[d]+(span/8)*j; }
    }
    LocalTensor<float> coords(TPosition::VECCALC,0,16384);
    LocalTensor<uint8_t> pages(TPosition::VECCALC,65536,16384);
    LocalTensor<uint32_t> stride(TPosition::VECCALC,81920,1024);
    LocalTensor<float> raw(TPosition::VECCALC,90112,2048);
    LocalTensor<float> serial(TPosition::VECCALC,106496,1024);
    LocalTensor<float> px(TPosition::VECCALC,114688,2048),py(TPosition::VECCALC,122880,2048);
    LocalTensor<float> pid(TPosition::VECCALC,131072,2048),dist(TPosition::VECCALC,139264,2048);
    LocalTensor<float> term(TPosition::VECCALC,147456,2048),hits(TPosition::VECCALC,155648,2048);
    LocalTensor<uint8_t> mask(TPosition::VECCALC,163840,1024),tmp(TPosition::VECCALC,164864,1024);
    LocalTensor<int64_t> out(TPosition::VECCALC,166*1024,2048);
    GlobalTensor<int64_t> row0,row1;
    row0.SetGlobalBuffer(a.o0); row1.SetGlobalBuffer(a.o1);
    auto pairs=stride.ReinterpretCast<int64_t>();
    for (int j=0;j<1024;j+=2) { pairs.SetValue(j/2,((int64_t)(8*j+8)<<32)|(8*j)); }
    for (int j=0;j<8;++j) { serial.SetValue(j,(float)j); }
    PipeBarrier<PIPE_ALL>();
    for (int j=8;j<1024;j*=2) { Adds(serial[j],serial,(float)j,j); PipeBarrier<PIPE_V>(); }
    for (int st=0;st<a.n;st+=1024) {
        int len=a.n-st<1024 ? (int)(a.n-st) : 1024;
        int bulk=len & ~(FP16?15:7);
        if (bulk) {
            if (FP16) {
                GlobalTensor<half> g; g.SetGlobalBuffer(reinterpret_cast<__gm__ half*>(a.x));
                auto h=hits.ReinterpretCast<half>();
                DataCopy(h,g[2*st],2*bulk); PipeBarrier<PIPE_ALL>();
                Cast(raw,h,RoundMode::CAST_NONE,2*bulk); PipeBarrier<PIPE_V>();
            } else {
                GlobalTensor<float> g; g.SetGlobalBuffer(reinterpret_cast<__gm__ float*>(a.x));
                DataCopy(raw,g[2*st],2*bulk); PipeBarrier<PIPE_ALL>();
            }
            Gather(coords[st],raw,stride,0u,(uint32_t)bulk);
            Gather(coords[8192+st],raw,stride,4u,(uint32_t)bulk); PipeBarrier<PIPE_ALL>();
        }
        for (int j=bulk;j<len;++j) {
            float x,y,z; RadiusLoadPoint<2,FP16>(a.x,st+j,x,y,z);
            coords.SetValue(st+j,x); coords.SetValue(8192+st+j,y);
        }
    }
    PipeBarrier<PIPE_ALL>();
    int al=((int)a.n+63)&~63;
    for (int d=0;d<2;++d) {
        for (int b=0;b<8;++b) {
            auto page=pages[(d*8+b)*1024];
            if (b<7) { CompareScalar(page,coords[d*8192],cut[d][b+1]+2*a.r,CMPMODE::LE,al); }
            if (b) { CompareScalar(b==7 ? page : tmp,coords[d*8192],cut[d][b]-2*a.r,CMPMODE::GE,al); }
            PipeBarrier<PIPE_ALL>();
            if (b && b<7) {
                auto w=page.ReinterpretCast<int64_t>(),v=tmp.ReinterpretCast<int64_t>();
                for (int j=0;j<al/64;++j) { w.SetValue(j,w.GetValue(j)&v.GetValue(j)); }
                PipeBarrier<PIPE_ALL>();
            }
        }
    }
    int k=(int)a.k;
    for (int64_t start=q0;start<q1;start+=32) {
        int nq=q1-start<32 ? (int)(q1-start) : 32;
        int head[64],next[32],counts[32];
        float ys[2][32];
        for (int c=0;c<64;++c) { head[c]=-1; }
        for (int q=nq-1;q>=0;--q) {
            float z;
            RadiusLoadPoint<2,FP16>(a.y,start+q,ys[0][q],ys[1][q],z);
            int bin[2]={};
            for (int d=0;d<2;++d) { while (bin[d]<7 && ys[d][q]>=cut[d][bin[d]+1]) { ++bin[d]; } }
            int cell=bin[0]+8*bin[1]; next[q]=head[cell]; head[cell]=q; counts[q]=0;
        }
        Duplicate(out.ReinterpretCast<int32_t>(),(int32_t)-1,2*nq*k); PipeBarrier<PIPE_ALL>();
        for (int cell=0;cell<64;++cell) {
            if (head[cell]<0) { continue; }
            auto xw=pages[(cell%8)*1024].ReinterpretCast<int64_t>();
            auto yw=pages[(8+cell/8)*1024].ReinterpretCast<int64_t>();
            int used=0;
            for (int st=0;st<a.n;st+=1024) {
                int len=a.n-st<1024 ? (int)(a.n-st) : 1024;
                int padded=(len+63)&~63;
                auto w=mask.ReinterpretCast<int64_t>();
                for (int j=0;j<padded/64;++j) { w.SetValue(j,xw.GetValue(st/64+j)&yw.GetValue(st/64+j)); }
                Adds(dist,serial,(float)st,padded); PipeBarrier<PIPE_ALL>();
                uint64_t num=0;
                auto bits=mask.ReinterpretCast<uint32_t>();
                GatherMask(px[used].ReinterpretCast<int32_t>(),coords[st].ReinterpretCast<int32_t>(),bits,true,(uint32_t)len,{1,1,0,0},num);
                GatherMask(py[used].ReinterpretCast<int32_t>(),coords[8192+st].ReinterpretCast<int32_t>(),bits,true,(uint32_t)len,{1,1,0,0},num);
                GatherMask(pid[used].ReinterpretCast<int32_t>(),dist.ReinterpretCast<int32_t>(),bits,true,(uint32_t)len,{1,1,0,0},num);
                PipeBarrier<PIPE_ALL>();
                int end=used+(int)num; used=(end+7)&~7;
                for (int j=end;j<used;++j) { pid.SetValue(j,-1); }
                if (!used || (used<1024 && st+len<a.n)) { continue; }
                PipeBarrier<PIPE_ALL>();
                int active=(used+63)&~63;
                for (int q=head[cell];q>=0;q=next[q]) {
                    int count=counts[q];
                    if (count==k) { continue; }
                    Adds(dist,px,-ys[0][q],active); Adds(term,py,-ys[1][q],active); PipeBarrier<PIPE_V>();
                    Mul(dist,dist,dist,active); Mul(term,term,term,active); PipeBarrier<PIPE_V>();
                    Add(dist,dist,term,active); PipeBarrier<PIPE_V>();
                    CompareScalar(mask,dist,a.r2,CMPMODE::LE,active); PipeBarrier<PIPE_V>();
                    uint64_t nh=0;
                    GatherMask(hits.ReinterpretCast<int32_t>(),pid.ReinterpretCast<int32_t>(),bits,true,(uint32_t)used,{1,1,0,0},nh);
                    PipeBarrier<PIPE_ALL>();
                    for (int j=0;j<(int)nh && count<k;++j) {
                        int id=(int)hits.GetValue(j);
                        if (id>=0 && (!a.ignSame || id!=start+q)) { out.SetValue(q*k+count++,id); }
                    }
                    counts[q]=count;
                }
                used=0;
            }
        }
        PipeBarrier<PIPE_ALL>(); DataCopy(row1[start*k],out,nq*k); PipeBarrier<PIPE_ALL>();
        for (int q=0;q<nq;++q) {
            for (int j=0;j<counts[q];++j) { out.SetValue(q*k+j,start+q); }
        }
        PipeBarrier<PIPE_ALL>(); DataCopy(row0[start*k],out,nq*k); PipeBarrier<PIPE_ALL>();
    }
    return true;
}
