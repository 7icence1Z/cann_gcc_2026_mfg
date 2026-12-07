__aicore__ inline int RadiusFirstBelow(LocalTensor<float> keys,float threshold,bool inclusive) {
    int lo=0,hi=2048;
    while (lo<hi) {
        int mid=(lo+hi)/2;
        float v=keys.GetValue(mid);
        if (v>threshold || (!inclusive && v==threshold)) { lo=mid+1; }
        else { hi=mid; }
    }
    return lo;
}

template<int DD,bool FP16>
__aicore__ inline bool RadiusSortedSlabs(const RadiusCoreArgs &a,int64_t q0,int64_t q1,
                                         int64_t a0,int64_t b0,int64_t a1,int64_t b1) {
    constexpr int N=2048,BINS=64;
    if (a.seg || a.n<1024 || a.n>65535 || a.m<512 || a.k<8 || a.k>128 || (a.k&7) ||
        q1-q0>4096 || a0 || a1 || b0<a.m*a.k || b1<a.m*a.k || ((uint64_t)a.o0&63u) ||
        !(a.r2>=1.17549435e-38f && a.r2<=3.40282346e38f && a.r>0)) { return false; }
    float low[3]={},high[3]={};
    for (int i=0;i<16;++i) {
        float p[3]; RadiusLoadPoint<DD,FP16>(a.y,i*(a.m-1)/15,p[0],p[1],p[2]);
        for (int d=0;d<DD;++d) {
            if (!(p[d]>=-1e30f && p[d]<=1e30f)) { return false; }
            if (!i || p[d]<low[d]) { low[d]=p[d]; }
            if (!i || p[d]>high[d]) { high[d]=p[d]; }
        }
    }
    int axis=0;
    for (int d=1;d<DD;++d) { if (high[d]-low[d]>high[axis]-low[axis]) { axis=d; } }
    float span=high[axis]-low[axis];
    if (!(span>8*a.r)) { return false; }
    float cuts[BINS]; int lower[BINS],upper[BINS];
    for (int b=1;b<BINS;++b) { cuts[b]=low[axis]+(span/BINS)*b; }
    LocalTensor<uint32_t> offsets(TPosition::VECCALC,0,N);
    LocalTensor<float> serial(TPosition::VECCALC,8192,N),planes(TPosition::VECCALC,16384,3*N);
    LocalTensor<float> sorted(TPosition::VECCALC,40960,3*N),temp(TPosition::VECCALC,65536,2*N);
    LocalTensor<float> records(TPosition::VECCALC,81920,2*N),keys(TPosition::VECCALC,98304,N);
    LocalTensor<uint32_t> perm(TPosition::VECCALC,106496,N);
    LocalTensor<float> dist(TPosition::VECCALC,114688,N),term(TPosition::VECCALC,122880,N);
    LocalTensor<float> hits(TPosition::VECCALC,131072,N);
    LocalTensor<uint8_t> mask(TPosition::VECCALC,139264,N/8),bins(TPosition::VECCALC,159744,4096);
    LocalTensor<int32_t> counts(TPosition::VECCALC,143360,4096);
    int nq=(int)(q1-q0),k=(int)a.k;
    Duplicate(counts,0,(nq+7)&~7);
    for (int j=0;j<8;++j) { serial.SetValue(j,(float)j); }
    PipeBarrier<PIPE_ALL>();
    for (int span=8;span<N;span*=2) { Adds(serial[span],serial,(float)span,span); PipeBarrier<PIPE_V>(); }
    for (int q=0;q<nq;++q) {
        float p[3]; RadiusLoadPoint<DD,FP16>(a.y,q0+q,p[0],p[1],p[2]);
        int l=0,h=BINS;
        while (l+1<h) { int mid=(l+h)/2; if (p[axis]>=cuts[mid]) { l=mid; } else { h=mid; } }
        bins.SetValue(q,l);
    }
    for (int j=0;j<N;j+=2) {
        uint64_t off=4*DD*j;
        offsets.ReinterpretCast<int64_t>().SetValue(j/2,(int64_t)(((off+4*DD)<<32)|off));
    }
    PipeBarrier<PIPE_ALL>();
    for (int st=0;st<a.n;st+=N) {
        int len=a.n-st<N ? (int)a.n-st : N;
        int bulk=len&~(FP16?15:7);
        if (len<N) { Duplicate(planes,0.0f,DD*N); PipeBarrier<PIPE_ALL>(); }
        LocalTensor<float> raw(TPosition::VECCALC,81920,3*N);
        if (bulk) {
            if (FP16) {
                auto h=sorted.ReinterpretCast<half>();
                GlobalTensor<half> g; g.SetGlobalBuffer(reinterpret_cast<__gm__ half*>(a.x));
                DataCopy(h,g[DD*st],DD*bulk); PipeBarrier<PIPE_ALL>();
                Cast(raw,h,RoundMode::CAST_NONE,DD*bulk);
            } else {
                GlobalTensor<float> g; g.SetGlobalBuffer(reinterpret_cast<__gm__ float*>(a.x));
                DataCopy(raw,g[DD*st],DD*bulk);
            }
        }
        PipeBarrier<PIPE_ALL>();
        for (int j=bulk;j<len;++j) {
            float p[3]; RadiusLoadPoint<DD,FP16>(a.x,st+j,p[0],p[1],p[2]);
            for (int d=0;d<DD;++d) { raw.SetValue(DD*j+d,p[d]); }
        }
        PipeBarrier<PIPE_ALL>();
        for (int d=0;d<DD;++d) { Gather(planes[d*N],raw,offsets,(uint32_t)(4*d),(uint32_t)len); }
        PipeBarrier<PIPE_ALL>();
        // Keys alone are sanitized. The final arithmetic always sees the original coordinates.
        auto axisPlane=planes[axis*N];
#ifdef RADIUS_NATIVE_AND
        Abs(term,axisPlane,N);
#else
        for (int j=0;j<N;++j) { float v=axisPlane.GetValue(j); term.SetValue(j,v<0 ? -v : v); }
#endif
        PipeBarrier<PIPE_V>();
        CompareScalar(mask,term,3.402823466e38f,CMPMODE::LE,N); PipeBarrier<PIPE_ALL>();
        auto words=mask.ReinterpretCast<int64_t>();
        Adds(keys,axisPlane,0.0f,N); PipeBarrier<PIPE_ALL>();
        for (int w=0;w<(len+63)/64;++w) {
            uint64_t bad=~(uint64_t)words.GetValue(w);
            while (bad) { keys.SetValue(w*64+__builtin_ctzll(bad),-3.402823466e38f); bad&=bad-1; }
        }
        for (int j=len;j<N;++j) { keys.SetValue(j,-3.402823466e38f); }
#ifdef RADIUS_NATIVE_AND
        Muls(term,serial,4.0f,N); PipeBarrier<PIPE_V>();
        Cast(perm.ReinterpretCast<int32_t>(),term,RoundMode::CAST_RINT,N); PipeBarrier<PIPE_ALL>();
        Sort<float,true>(records,keys,perm,temp,N/32); PipeBarrier<PIPE_ALL>();
        Extract(keys,perm,records,N/32); PipeBarrier<PIPE_ALL>();
#else
        for (int j=0;j<N;++j) { perm.SetValue(j,4*j); }
        for (int j=1;j<N;++j) {
            float v=keys.GetValue(j); uint32_t id=perm.GetValue(j); int pos=j;
            while (pos && keys.GetValue(pos-1)<v) {
                keys.SetValue(pos,keys.GetValue(pos-1)); perm.SetValue(pos,perm.GetValue(pos-1)); --pos;
            }
            keys.SetValue(pos,v); perm.SetValue(pos,id);
        }
#endif
        for (int d=0;d<DD;++d) { Gather(sorted[d*N],planes[d*N],perm,0u,(uint32_t)N); }
        Gather(temp,serial,perm,0u,(uint32_t)N); PipeBarrier<PIPE_ALL>();
        for (int b=0;b<BINS;++b) {
            lower[b]=b+1==BINS ? 0 : RadiusFirstBelow(keys,cuts[b+1]+2*a.r,true);
            upper[b]=!b ? N : RadiusFirstBelow(keys,cuts[b]-2*a.r,false);
        }
        int pending=0;
        for (int q=0;q<nq;++q) {
            int count=counts.GetValue(q);
            if (count==k) { continue; }
            int b=bins.GetValue(q),lo=lower[b],hi=upper[b];
            if (hi<=lo) { ++pending; continue; }
            int start=lo&~63,al=(hi-start+63)&~63;
            int64_t i=q0+q; float y[3]; RadiusLoadPoint<DD,FP16>(a.y,i,y[0],y[1],y[2]);
            for (int d=0;d<DD;++d) {
                auto dest=d?term:dist;
                Adds(dest,sorted[d*N+start],-y[d],al); PipeBarrier<PIPE_V>();
                Mul(dest,dest,dest,al); PipeBarrier<PIPE_V>();
                if (d) { Add(dist,dist,term,al); PipeBarrier<PIPE_V>(); }
            }
            CompareScalar(mask,dist,a.r2,CMPMODE::LE,al); PipeBarrier<PIPE_ALL>();
            if (start!=lo) { words.SetValue(0,(int64_t)((uint64_t)words.GetValue(0)&(~0ull<<(lo-start)))); }
            PipeBarrier<PIPE_ALL>(); uint64_t nh=0;
            GatherMask(hits.ReinterpretCast<int32_t>(),temp[start].ReinterpretCast<int32_t>(),
                       mask.ReinterpretCast<uint32_t>(),true,(uint32_t)(hi-start),{1,1,0,0},nh);
            PipeBarrier<PIPE_ALL>();
            if (nh==1) {
                int j=(int)hits.GetValue(0);
                if (j<len && (!a.ignSame || st+j!=i)) {
                    a.o0[i*k+count]=i; a.o1[i*k+count]=st+j; ++count;
                }
            } else if (nh) {
                uint64_t marked[N/64]={};
                for (int t=0;t<(int)nh;++t) {
                    int j=(int)hits.GetValue(t);
                    if (j<len && (!a.ignSame || st+j!=i)) { marked[j/64]|=1ull<<(j&63); }
                }
                for (int w=0;w<(len+63)/64 && count<k;++w) {
                    uint64_t bits=marked[w];
                    while (bits && count<k) {
                        a.o0[i*k+count]=i; a.o1[i*k+count++]=st+64*w+__builtin_ctzll(bits); bits&=bits-1;
                    }
                }
            }
            counts.SetValue(q,count); pending+=count<k;
        }
        PipeBarrier<PIPE_ALL>();
        if (!pending) { break; }
    }
    auto fill=temp.ReinterpretCast<int64_t>();
    Duplicate(temp.ReinterpretCast<int32_t>(),-1,2*k); PipeBarrier<PIPE_ALL>();
    GlobalTensor<int64_t> g0,g1; g0.SetGlobalBuffer(a.o0); g1.SetGlobalBuffer(a.o1);
    for (int q=0;q<nq;++q) {
        int j=counts.GetValue(q); int64_t at=(q0+q)*k;
        for (;j<k && (j&7);++j) { a.o0[at+j]=-1; a.o1[at+j]=-1; }
        if (j<k) { DataCopy(g0[at+j],fill,k-j); DataCopy(g1[at+j],fill,k-j); }
    }
    PipeBarrier<PIPE_ALL>(); return true;
}
