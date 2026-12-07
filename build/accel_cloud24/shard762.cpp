#ifdef RADIUS_HAVE_VEC
struct RadiusShardPlan {
    float low[3],high[3],scale[3];
    int side,cells,table,qcap,cap;
    int64_t stride;
};

template<int DD,bool HALF>
__aicore__ inline bool RadiusShardLayout(const RadiusCoreArgs &a,int bn,RadiusShardPlan &p) {
    if (a.seg || bn<2 || bn>64 || a.n<1024 || a.n>65535 || a.m<1024 ||
        a.m>65535 || a.k<8 || a.k>128 || (a.k&7) || ((uint64_t)a.o0&63u) ||
        (a.n+bn-1)/bn>4096 || (a.m+bn-1)/bn>1024 ||
        !(a.r>0 && a.r2>=1.17549435e-38f && a.r2<=3.40282346e38f)) { return false; }
    p.side=DD==2 && a.n>=8192 ? 16 : 8;
    p.cells=DD==2 ? p.side*p.side : p.side*p.side*p.side;
    for (int s=0;s<32;++s) {
        float y[3]; RadiusLoadPoint<DD,HALF>(a.y,s*(a.m-1)/31,y[0],y[1],y[2]);
        for (int d=0;d<DD;++d) {
            if (!(y[d]>=-1e30f && y[d]<=1e30f)) { return false; }
            if (!s || y[d]<p.low[d]) { p.low[d]=y[d]; }
            if (!s || y[d]>p.high[d]) { p.high[d]=y[d]; }
        }
    }
    for (int d=0;d<DD;++d) {
        float span=p.high[d]-p.low[d];
        if (!(span>4*a.r*p.side)) { return false; }
        p.scale[d]=p.side/span;
    }
    p.stride=((a.m*a.k*2)/bn)&~15LL;
    p.table=(p.cells+16)&~15;
    p.qcap=((int)((a.m+bn-1)/bn)+15)&~15;
    int64_t cap=p.stride-16-2*p.table-p.qcap;
    p.cap=cap>16384 ? 16384 : (int)cap;
    return p.cap>=((a.n+bn-1)/bn);
}

__aicore__ inline int RadiusShardBin(const RadiusShardPlan &p,int d,float v) {
    if (!(v>p.low[d])) { return 0; }
    if (!(v<p.high[d])) { return p.side-1; }
    int b=(int)((v-p.low[d])*p.scale[d]);
    return b<p.side ? b : p.side-1;
}

template<int DD,bool HALF>
__aicore__ inline void RadiusShardPublish(const RadiusCoreArgs &a,const RadiusShardPlan &p,int bid,int bn) {
    int nx0=(int)(a.n*bid/bn),nx1=(int)(a.n*(bid+1)/bn);
    int my0=(int)(a.m*bid/bn),my1=(int)(a.m*(bid+1)/bn);
    LocalTensor<int32_t> codes(TPosition::VECCALC,0,4096);
    LocalTensor<int32_t> xp(TPosition::VECCALC,16384,528),yp(TPosition::VECCALC,18688,528);
    LocalTensor<int32_t> xc(TPosition::VECCALC,21504,528),yc(TPosition::VECCALC,23808,528);
    LocalTensor<int32_t> ids(TPosition::VECCALC,32768,16384),queries(TPosition::VECCALC,98304,1024);
    LocalTensor<int32_t> qbin(TPosition::VECCALC,102400,1024),flag(TPosition::VECCALC,106496,16);
    Duplicate(xc,0,p.table); Duplicate(yc,0,p.table); PipeBarrier<PIPE_ALL>();
    for (int j=nx0;j<nx1;++j) {
        float point[3]; RadiusLoadPoint<DD,HALF>(a.x,j,point[0],point[1],point[2]);
        int base=0,mask=0;
        for (int d=DD-1;d>=0;--d) {
            int l=RadiusShardBin(p,d,point[d]-2*a.r),h=RadiusShardBin(p,d,point[d]+2*a.r);
            // A point can touch at most two bins per axis with this layout. Roundoff is checked.
            if (h-l>1) { flag.SetValue(0,-1); goto radius_shard_publish_flag; }
            base=base*p.side+l;
            mask|=(h>l)<<d;
        }
        codes.SetValue(j-nx0,base*8+mask);
        for (int sub=mask;;sub=(sub-1)&mask) {
            int c=base+(sub&1)+((sub>>1)&1)*p.side+(sub>>2)*p.side*p.side;
            xc.SetValue(c,xc.GetValue(c)+1);
            if (!sub) { break; }
        }
    }
    for (int i=my0;i<my1;++i) {
        float y[3]; RadiusLoadPoint<DD,HALF>(a.y,i,y[0],y[1],y[2]);
        int c=0; for (int d=DD-1;d>=0;--d) { c=c*p.side+RadiusShardBin(p,d,y[d]); }
        qbin.SetValue(i-my0,c); yc.SetValue(c,yc.GetValue(c)+1);
    }
    {
        int x=0,y=0;
        for (int c=0;c<p.cells;++c) {
            int count=xc.GetValue(c),nq=yc.GetValue(c);
            xp.SetValue(c,x); xc.SetValue(c,x); yp.SetValue(c,y); yc.SetValue(c,y);
            x+=count; y+=nq;
        }
        if (x>p.cap) { flag.SetValue(0,-1); goto radius_shard_publish_flag; }
        xp.SetValue(p.cells,x); yp.SetValue(p.cells,y);
        for (int j=nx0;j<nx1;++j) {
            int code=codes.GetValue(j-nx0),base=code/8,mask=code&7;
            for (int sub=mask;;sub=(sub-1)&mask) {
                int c=base+(sub&1)+((sub>>1)&1)*p.side+(sub>>2)*p.side*p.side;
                int pos=xc.GetValue(c); ids.SetValue(pos,j); xc.SetValue(c,pos+1);
                if (!sub) { break; }
            }
        }
        for (int i=my0;i<my1;++i) {
            int c=qbin.GetValue(i-my0),pos=yc.GetValue(c);
            queries.SetValue(pos,i); yc.SetValue(c,pos+1);
        }
        GlobalTensor<int32_t> g; g.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t*>(a.o0)+bid*p.stride);
        PipeBarrier<PIPE_ALL>();
        DataCopy(g[16],xp,p.table); DataCopy(g[16+p.table],yp,p.table);
        if (y) { DataCopy(g[16+2*p.table],queries,(y+7)&~7); }
        if (x) { DataCopy(g[16+2*p.table+p.qcap],ids,(x+7)&~7); }
        flag.SetValue(0,1);
    }
radius_shard_publish_flag:
    GlobalTensor<int32_t> g; g.SetGlobalBuffer(reinterpret_cast<__gm__ int32_t*>(a.o0)+bid*p.stride);
    PipeBarrier<PIPE_ALL>(); DataCopy(g,flag,16); PipeBarrier<PIPE_ALL>();
}

template<int DD,bool HALF>
__aicore__ inline void RadiusShardTile(const RadiusCoreArgs &a,const RadiusShardPlan &p,int bn,
                                       const int *starts,const int *ends,const int *rows,int nq) {
    constexpr int SIZE=1024;
    LocalTensor<float> vals(TPosition::VECCALC,0,4*SIZE),delta(TPosition::VECCALC,16384,SIZE);
    LocalTensor<float> term(TPosition::VECCALC,20480,SIZE),hits(TPosition::VECCALC,24576,SIZE);
    LocalTensor<uint8_t> mask(TPosition::VECCALC,28672,SIZE/8);
    LocalTensor<int64_t> out(TPosition::VECCALC,32768,8192);
    float ys[3][64]; int counts[64]={};
    for (int q=0;q<nq;++q) { RadiusLoadPoint<DD,HALF>(a.y,rows[q],ys[0][q],ys[1][q],ys[2][q]); }
    Duplicate(out.ReinterpretCast<int32_t>(),-1,2*nq*(int)a.k); PipeBarrier<PIPE_ALL>();
    __gm__ int32_t *scratch=reinterpret_cast<__gm__ int32_t*>(a.o0);
    int used=0;
    for (int s=0;s<bn;++s) {
        auto list=scratch+s*p.stride+16+2*p.table+p.qcap;
        int j=starts[s];
        do {
            for (;j<ends[s] && used<SIZE;++j) {
                int id=list[j];
                float pt[3]; RadiusLoadPoint<DD,HALF>(a.x,id,pt[0],pt[1],pt[2]);
                for (int d=0;d<DD;++d) { vals.SetValue(d*SIZE+used,pt[d]); }
                vals.SetValue(3*SIZE+used,(float)id); ++used;
            }
            if (!used || (used<SIZE && s+1<bn)) { break; }
            int al=(used+63)&~63,active=0;
            PipeBarrier<PIPE_ALL>();
            for (int q=0;q<nq;++q) {
                int count=counts[q];
                if (count==a.k) { continue; }
                for (int d=0;d<DD;++d) {
                    auto dest=d ? term : delta;
                    Adds(dest,vals[d*SIZE],-ys[d][q],al); PipeBarrier<PIPE_V>();
                    Mul(dest,dest,dest,al); PipeBarrier<PIPE_V>();
                    if (d) { Add(delta,delta,term,al); PipeBarrier<PIPE_V>(); }
                }
                CompareScalar(mask,delta,a.r2,CMPMODE::LE,al); PipeBarrier<PIPE_V>();
                uint64_t nh=0;
                GatherMask(hits.ReinterpretCast<int32_t>(),vals[3*SIZE].ReinterpretCast<int32_t>(),
                           mask.ReinterpretCast<uint32_t>(),true,(uint32_t)used,{1,1,0,0},nh);
                PipeBarrier<PIPE_ALL>();
                for (int t=0;t<(int)nh && count<a.k;++t) {
                    int id=(int)hits.GetValue(t);
                    if (!a.ignSame || id!=rows[q]) { out.SetValue(q*a.k+count++,id); }
                }
                counts[q]=count; active+=count<a.k;
            }
            PipeBarrier<PIPE_ALL>(); used=0;
            if (!active) { goto radius_shard_flush; }
        } while (j<ends[s]);
    }
radius_shard_flush:
    GlobalTensor<int64_t> row; row.SetGlobalBuffer(a.o1);
    PipeBarrier<PIPE_ALL>();
    for (int q=0;q<nq;++q) { DataCopy(row[rows[q]*a.k],out[q*a.k],(uint32_t)a.k); }
    PipeBarrier<PIPE_ALL>();
}

template<int DD,bool HALF>
__aicore__ inline void RadiusShardConsume(const RadiusCoreArgs &a,const RadiusShardPlan &p,int bid,int bn) {
    __gm__ int32_t *scratch=reinterpret_cast<__gm__ int32_t*>(a.o0);
    for (int c=bid;c<p.cells;c+=bn) {
        int starts[64],ends[64],rows[64],count=0;
        for (int s=0;s<bn;++s) {
            auto base=scratch+s*p.stride+16;
            starts[s]=base[c]; ends[s]=base[c+1];
        }
        for (int s=0;s<bn;++s) {
            auto index=scratch+s*p.stride+16+p.table;
            int first=index[c],end=index[c+1];
            for (int j=first;j<end;++j) {
                rows[count++]=index[p.table+j];
                if (count==64) { RadiusShardTile<DD,HALF>(a,p,bn,starts,ends,rows,count); count=0; }
            }
        }
        if (count) { RadiusShardTile<DD,HALF>(a,p,bn,starts,ends,rows,count); }
    }
}

__aicore__ inline void RadiusShardFinish(const RadiusCoreArgs &a,int bid,int bn) {
    LocalTensor<int64_t> ids(TPosition::VECCALC,0,4096),queries(TPosition::VECCALC,32768,4096);
    GlobalTensor<int64_t> row0,row1; row0.SetGlobalBuffer(a.o0); row1.SetGlobalBuffer(a.o1);
    int k=(int)a.k,q0=a.m*bid/bn,q1=a.m*(bid+1)/bn;
    for (int i=q0;i<q1;) {
        int len=q1-i<4096/k ? q1-i : 4096/k;
        DataCopy(ids,row1[i*k],len*k);
        Duplicate(queries.ReinterpretCast<int32_t>(),-1,2*len*k); PipeBarrier<PIPE_ALL>();
        for (int q=0;q<len;++q) {
            for (int h=0;h<k && ids.GetValue(q*k+h)>=0;++h) { queries.SetValue(q*k+h,i+q); }
        }
        PipeBarrier<PIPE_ALL>(); DataCopy(row0[i*k],queries,len*k); PipeBarrier<PIPE_ALL>();
        i+=len;
    }
}
#endif
