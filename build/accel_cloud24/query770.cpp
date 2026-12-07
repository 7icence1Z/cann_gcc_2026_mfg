struct RadiusQueryPostsPlan {
    int width[3], cells, stride, heldRows;
    float cuts[3][16];
};

template<int DD,bool FP16>
__aicore__ inline bool RadiusQueryPostsLayout(const RadiusCoreArgs &a,int bn,RadiusQueryPostsPlan &p) {
    if (a.seg || a.m<512 || a.m>65535 || a.n<512 || a.k<8 || a.k>128 || (a.k&7) ||
        bn<2 || bn>64 || (a.m+bn-1)/bn>4096 || ((uint64_t)a.o0&63u) ||
        !(a.r>0 && a.r2>=1.17549435e-38f && a.r2<=3.402823466e38f)) { return false; }
    p.cells=a.n>32768 ? 40 : 80;
    p.width[0]=DD==3 ? 5 : p.cells==40 ? 8 : 16;
    p.width[1]=DD==3 ? 4 : 5;
    p.width[2]=DD==2 ? 1 : p.cells==40 ? 2 : 4;
    p.stride=(96+(int)((a.m+bn-1)/bn)+31)&~31;
    p.heldRows=(bn*p.stride+4*(int)a.k-1)/(4*(int)a.k);
    if (p.heldRows>a.m) { return false; }
    float lo[3],hi[3];
    for (int s=0;s<32;++s) {
        float y[3]; RadiusLoadPoint<DD,FP16>(a.y,s*(a.m-1)/31,y[0],y[1],y[2]);
        for (int d=0;d<DD;++d) {
            if (!(y[d]>=-1e30f && y[d]<=1e30f)) { return false; }
            if (!s || y[d]<lo[d]) { lo[d]=y[d]; }
            if (!s || y[d]>hi[d]) { hi[d]=y[d]; }
        }
    }
    for (int d=0;d<DD;++d) {
        const float span=hi[d]-lo[d];
        if (!(span>4*a.r)) { return false; }
        for (int b=1;b<p.width[d];++b) { p.cuts[d][b]=lo[d]+(span/p.width[d])*b; }
    }
    return true;
}

template<int DD,bool FP16>
__aicore__ inline void RadiusQueryPostsBuild(const RadiusCoreArgs &a,const RadiusQueryPostsPlan &p,int bid,int bn) {
    const int start=a.m*bid/bn, end=a.m*(bid+1)/bn;
    LocalTensor<uint16_t> labels(TPosition::VECCALC,0,4096),posts(TPosition::VECCALC,8192,4192);
    int next[80]={};
    for (int q=start;q<end;++q) {
        float y[3]; RadiusLoadPoint<DD,FP16>(a.y,q,y[0],y[1],y[2]);
        int cell=0;
        for (int d=DD-1;d>=0;--d) {
            int lo=0,hi=p.width[d];
            while (lo+1<hi) {
                int mid=(lo+hi)/2;
                if (y[d]>=p.cuts[d][mid]) { lo=mid; } else { hi=mid; }
            }
            cell=cell*p.width[d]+lo;
        }
        labels.SetValue(q-start,(uint16_t)cell); ++next[cell];
    }
    int used=0;
    for (int c=0;c<p.cells;++c) {
        int size=next[c]; next[c]=used; posts.SetValue(c,(uint16_t)used); used+=size;
    }
    posts.SetValue(p.cells,(uint16_t)used);
    for (int q=start;q<end;++q) {
        int c=labels.GetValue(q-start); posts.SetValue(96+next[c]++,(uint16_t)q);
    }
    GlobalTensor<uint16_t> dst; dst.SetGlobalBuffer(reinterpret_cast<__gm__ uint16_t*>(a.o0)+bid*p.stride);
    PipeBarrier<PIPE_ALL>(); DataCopy(dst,posts,(96+used+15)&~15); PipeBarrier<PIPE_ALL>();
}

template<int DD,bool FP16>
__aicore__ inline void RadiusQueryPostsConsume(const RadiusCoreArgs &a,const RadiusQueryPostsPlan &p,int bid,int bn) {
    RadiusCellUB u; RadiusRootSerial<DD>(u);
    auto gm=reinterpret_cast<__gm__ uint16_t*>(a.o0);
    for (int c=bid;c<p.cells;c+=bn) {
        int used=0;
        for (int s=0;s<bn;++s) {
            auto post=gm+s*p.stride;
            int start=post[c],end=post[c+1];
            for (int j=start;j<end;++j) {
                u.rows.SetValue(used++,post[96+j]);
                if (used==512) { RadiusCellGroup<DD,FP16>(a,u,0,0,used,p.heldRows); used=0; }
            }
        }
        if (used) { RadiusCellGroup<DD,FP16>(a,u,0,0,used,p.heldRows); }
    }
}
