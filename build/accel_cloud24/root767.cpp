#ifdef RADIUS_HAVE_VEC
struct RadiusRootPlan {
    float cuts[3][16];
    int width[3],roots[3],cells,capacity;
    int64_t stride;
};

template<int DD,bool FP16>
__aicore__ inline bool RadiusRootLayout(const RadiusCoreArgs &a,int bn,RadiusRootPlan &p) {
    if (a.seg || bn<8 || bn>64 || a.n<1024 || a.n>65535 || a.m<1024 || a.m>65535 ||
        a.k<8 || a.k>128 || (a.k&7) || ((uint64_t)a.o0&63u) || a.r2<1.17549435e-38f ||
        !(a.r>0 && a.r2<=3.402823466e38f)) { return false; }
    float lo[3]={},hi[3]={};
    for (int i=0;i<32;++i) {
        float v[3]; RadiusLoadPoint<DD,FP16>(a.y,i*(a.m-1)/31,v[0],v[1],v[2]);
        for (int d=0;d<DD;++d) {
            if (!(v[d]>=-1e30f && v[d]<=1e30f)) { return false; }
            if (!i || v[d]<lo[d]) { lo[d]=v[d]; }
            if (!i || v[d]>hi[d]) { hi[d]=v[d]; }
        }
    }
    p.width[0]=DD==2 ? 16 : 8; p.width[1]=DD==2 ? 8 : 4; p.width[2]=DD==2 ? 1 : 4;
    p.roots[0]=DD==2 ? 4 : 2; p.roots[1]=2; p.roots[2]=DD==2 ? 1 : 2;
    p.cells=128;
    for (int d=0;d<DD;++d) {
        float step=(hi[d]-lo[d])/p.width[d];
        if (!(step>0 && hi[d]-lo[d]>6*a.r)) { return false; }
        for (int b=1;b<p.width[d];++b) { p.cuts[d][b]=lo[d]+b*step; }
    }
    p.stride=(2*a.m*a.k/bn)&~15LL;
    p.capacity=(int)((p.stride-16)/(DD+1))&~15;
    return p.capacity>=128;
}

template<int DD>
__aicore__ inline void RadiusRootSerial(RadiusCellUB &u) {
    auto pairs=u.stride.template ReinterpretCast<int64_t>();
    for (int j=0;j<2048;j+=2) { uint64_t v=(uint64_t)j*(4*DD); pairs.SetValue(j/2,(int64_t)(((v+4*DD)<<32)|v)); }
    for (int j=0;j<8;++j) { u.serial.SetValue(j,(float)j); }
    PipeBarrier<PIPE_ALL>();
    for (int j=8;j<2048;j*=2) { Adds(u.serial[j],u.serial,(float)j,j); PipeBarrier<PIPE_V>(); }
}

template<int DD>
__aicore__ inline int RadiusRootPack(RadiusCellUB &u,int len,int used,const float *lo,const float *hi) {
    int al=(len+63)&~63;
    for (int d=0;d<DD;++d) {
        CompareScalar(u.cut(2*d),u.plane(d),lo[d],CMPMODE::GE,al);
        CompareScalar(u.cut(2*d+1),u.plane(d),hi[d],CMPMODE::LE,al);
    }
    PipeBarrier<PIPE_ALL>();
#ifdef RADIUS_NATIVE_AND
    auto bits=u.mask.ReinterpretCast<uint16_t>();
    And(bits,u.cut(0).ReinterpretCast<uint16_t>(),u.cut(1).ReinterpretCast<uint16_t>(),al/16);
    for (int d=2;d<2*DD;++d) { PipeBarrier<PIPE_V>(); And(bits,bits,u.cut(d).ReinterpretCast<uint16_t>(),al/16); }
#else
    for (int w=0;w<al/64;++w) {
        int64_t v=u.cut(0).ReinterpretCast<int64_t>().GetValue(w);
        for (int d=1;d<2*DD;++d) { v&=u.cut(d).ReinterpretCast<int64_t>().GetValue(w); }
        u.mask.ReinterpretCast<int64_t>().SetValue(w,v);
    }
#endif
    PipeBarrier<PIPE_ALL>(); uint64_t count=0;
    for (int d=0;d<=DD;++d) {
        auto src=d==DD ? u.work : u.plane(d);
        auto dst=d==DD ? u.packed(3) : u.packed(d);
        GatherMask(dst[used].ReinterpretCast<int32_t>(),src.ReinterpretCast<int32_t>(),u.mask.ReinterpretCast<uint32_t>(),
                   true,(uint32_t)len,{1,1,0,0},count);
    }
    PipeBarrier<PIPE_ALL>();
    int end=used+(int)count,pad=(end+15)&~15;
    for (int j=end;j<pad;++j) { u.packed(3).SetValue(j,-1.0f); }
    PipeBarrier<PIPE_ALL>(); return pad;
}

template<int DD,bool FP16>
__aicore__ inline void RadiusRootPublish(const RadiusCoreArgs &a,const RadiusRootPlan &p,int bid,int bn) {
    int root=bid%8,part=bid/8,parts=1+(bn-1-root)/8,blocks=((int)a.n+15)/16;
    int start=16*(blocks*part/parts),stop=16*(blocks*(part+1)/parts);
    if (stop>a.n) { stop=(int)a.n; }
    float lo[3],hi[3]; int code=root;
    for (int d=0;d<DD;++d) {
        int rd=code%p.roots[d],step=p.width[d]/p.roots[d]; code/=p.roots[d];
        lo[d]=rd ? p.cuts[d][rd*step]-2*a.r : -3.402823466e38f;
        hi[d]=rd+1<p.roots[d] ? p.cuts[d][(rd+1)*step]+2*a.r : 3.402823466e38f;
    }
    RadiusCellUB u; RadiusRootSerial<DD>(u);
    GlobalTensor<float> gm; gm.SetGlobalBuffer(reinterpret_cast<__gm__ float*>(a.o0)+bid*p.stride);
    int stored=0;
    for (int st=start;st<stop;st+=2048) {
        int len=stop-st<2048 ? stop-st : 2048;
        RadiusCellLoad<DD,FP16>(u,a.x,st,len);
        Adds(u.work,u.serial,(float)st,(len+63)&~63); PipeBarrier<PIPE_ALL>();
        int pad=RadiusRootPack<DD>(u,len,0,lo,hi);
        if (stored+pad>p.capacity) { stored=-1; break; }
        if (pad) {
            for (int d=0;d<=DD;++d) { DataCopy(gm[16+d*p.capacity+stored],u.packed(d==DD?3:d),pad); }
            PipeBarrier<PIPE_ALL>(); stored+=pad;
        }
    }
    Duplicate(u.dist,(float)stored,16); PipeBarrier<PIPE_ALL>(); DataCopy(gm,u.dist,16); PipeBarrier<PIPE_ALL>();
}

template<int DD,bool FP16>
__aicore__ inline void RadiusRootGroup(const RadiusCoreArgs &a,const RadiusRootPlan &p,RadiusCellUB &u,
                                       int root,int bn,int epoch,int first,int nq) {
    float lo[3],hi[3];
    for (int q=0;q<nq;++q) {
        float y[3]; RadiusLoadPoint<DD,FP16>(a.y,epoch+u.rows.GetValue(first+q),y[0],y[1],y[2]);
        for (int d=0;d<DD;++d) {
            u.ys.SetValue(d*512+q,y[d]);
            float v=y[d]>=-3.402823466e38f && y[d]<=3.402823466e38f ? y[d] : 0.0f;
            if (!q || v<lo[d]) { lo[d]=v; } if (!q || v>hi[d]) { hi[d]=v; }
        }
        u.counts.SetValue(q,0);
    }
    for (int d=0;d<DD;++d) { lo[d]-=2*a.r; hi[d]+=2*a.r; }
    auto scratch=reinterpret_cast<__gm__ float*>(a.o0);
    int used=0;
    for (int s=root;s<bn;s+=8) {
        GlobalTensor<float> gm; gm.SetGlobalBuffer(scratch+s*p.stride);
        int stored=(int)scratch[s*p.stride];
        for (int st=0;st<stored;st+=2048) {
            int len=stored-st<2048 ? stored-st : 2048;
            for (int d=0;d<=DD;++d) {
                auto dst=d==DD ? u.work : u.plane(d);
                DataCopy(dst,gm[16+d*p.capacity+st],len);
            }
            PipeBarrier<PIPE_ALL>();
            used=RadiusRootPack<DD>(u,len,used,lo,hi);
            if (used>=2048) {
                if (!RadiusCellExact<DD,true>(a,u,epoch,first,nq,used)) { used=0; goto radius_root_fill; }
                used=0;
            }
        }
    }
    if (used) { RadiusCellExact<DD,true>(a,u,epoch,first,nq,used); }
radius_root_fill:
    auto fill=u.raw.ReinterpretCast<int64_t>();
    Duplicate(u.raw.ReinterpretCast<int32_t>(),-1,2*(int)a.k); PipeBarrier<PIPE_ALL>();
    GlobalTensor<int64_t> row; row.SetGlobalBuffer(a.o1);
    for (int q=0;q<nq;++q) {
        int j=u.counts.GetValue(q); int64_t at=(epoch+u.rows.GetValue(first+q))*a.k;
        for (;j<a.k && (j&7);++j) { a.o1[at+j]=-1; }
        if (j<a.k) { DataCopy(row[at+j],fill,(uint32_t)(a.k-j)); }
    }
    PipeBarrier<PIPE_ALL>();
}

template<int DD,bool FP16>
__aicore__ inline void RadiusRootConsume(const RadiusCoreArgs &a,const RadiusRootPlan &p,int bid,int bn) {
    RadiusCellUB u; RadiusRootSerial<DD>(u);
    for (int cell=bid;cell<p.cells;cell+=bn) {
        int bin[3],key=cell,root=0,mult=1;
        for (int d=0;d<DD;++d) {
            bin[d]=key%p.width[d]; key/=p.width[d];
            root+=(bin[d]/(p.width[d]/p.roots[d]))*mult; mult*=p.roots[d];
        }
        for (int epoch=0;epoch<a.m;) {
            int len=(int)a.m-epoch;
            int count=RadiusCellRows<DD,FP16>(a,u,epoch,len,bin,p.width,p.cuts);
            for (int first=0;first<count;first+=512) {
                RadiusRootGroup<DD,FP16>(a,p,u,root,bn,epoch,first,count-first<512?count-first:512);
            }
            epoch+=len;
        }
    }
}

__aicore__ inline void RadiusRootFinish(const RadiusCoreArgs &a,int bid,int bn) {
    LocalTensor<int64_t> ids(TPosition::VECCALC,0,4096),out(TPosition::VECCALC,32768,4096);
    LocalTensor<float> v(TPosition::VECCALC,65536,4096);
    GlobalTensor<int64_t> g0,g1; g0.SetGlobalBuffer(a.o0); g1.SetGlobalBuffer(a.o1);
    int k=(int)a.k,q0=a.m*bid/bn,q1=a.m*(bid+1)/bn;
    for (int q=q0;q<q1;) {
        int len=q1-q<4096/k ? q1-q : 4096/k;
        DataCopy(ids,g1[q*k],len*k); PipeBarrier<PIPE_ALL>();
        for (int t=0;t<len;++t) {
            int l=0,h=k;
            while (l<h) { int mid=(l+h)/2; if (ids.GetValue(t*k+mid)>=0) { l=mid+1; } else { h=mid; } }
            Duplicate(v[t*k],(float)(q+t),k); PipeBarrier<PIPE_ALL>();
            int edge=(l+7)&~7;
            for (int j=l;j<edge;++j) { v.SetValue(t*k+j,-1.0f); }
            if (edge<k) { Duplicate(v[t*k+edge],-1.0f,k-edge); }
        }
        PipeBarrier<PIPE_ALL>();
#ifdef RADIUS_NATIVE_AND
        Cast(out,v,RoundMode::CAST_RINT,len*k);
#else
        for (int j=0;j<len*k;++j) { out.SetValue(j,(int64_t)v.GetValue(j)); }
#endif
        PipeBarrier<PIPE_ALL>(); DataCopy(g0[q*k],out,len*k); PipeBarrier<PIPE_ALL>(); q+=len;
    }
}
#endif
