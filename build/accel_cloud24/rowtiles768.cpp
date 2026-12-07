template<bool FP16>
__aicore__ inline bool RadiusBatchRowTiles(const RadiusCoreArgs &a,int64_t q0,int64_t q1,
                                            int64_t a0,int64_t b0,int64_t a1,int64_t b1) {
    if (a.m>128 || a.k<=0 || a.k>128) { return false; }
    constexpr int N=2048;
    LocalTensor<float> xy(TPosition::VECCALC,0,2*N),delta(TPosition::VECCALC,16384,2*N);
    LocalTensor<float> sums(TPosition::VECCALC,32768,N),query(TPosition::VECCALC,40960,8);
    LocalTensor<uint8_t> mask(TPosition::VECCALC,41024,N/8);
    LocalTensor<int64_t> out(TPosition::VECCALC,41344,256);
    GlobalTensor<int64_t> g0,g1; g0.SetGlobalBuffer(a.o0); g1.SetGlobalBuffer(a.o1);
    const int k=(int)a.k;
    const bool whole=!(k&7) && !((uint64_t)a.o0&63u) && !a0 && !a1 && b0>=a.m*k && b1>=a.m*k;
    int b=0;
    if (a.seg) {
        int h=(int)a.by;
        while (b+1<h) { int mid=(b+h)/2; if (a.py[mid]<=q0) { b=mid; } else { h=mid; } }
    }
    for (int64_t i=q0;i<q1;++i) {
        while (a.seg && b+1<a.by && a.py[b+1]<=i) { ++b; }
        int lo=a.seg && b<a.bx ? (int)a.px[b] : 0;
        int hi=!a.seg ? (int)a.n : b<a.bx ? (int)a.px[b+1] : 0;
        int count=0;
        // The two UB rows are 128 slots apart, also for unaligned or short output rows.
        Duplicate(out.ReinterpretCast<int32_t>(),-1,512); PipeBarrier<PIPE_ALL>();
        if (hi>lo && a.r>0) {
            float x,y,z; RadiusLoadPoint<2,FP16>(a.y,i,x,y,z);
            for (int p=0;p<8;p+=2) { query.SetValue(p,x); query.SetValue(p+1,y); }
            for (int st=lo&~63;st<hi && count<k;st+=N) {
                int len=hi-st<N ? hi-st : N,bulk=len&~(FP16?7:3);
                if (bulk) {
                    if (FP16) {
                        GlobalTensor<half> g; g.SetGlobalBuffer(reinterpret_cast<__gm__ half*>(a.x));
                        auto h=delta.ReinterpretCast<half>(); DataCopy(h,g[2*st],2*bulk);
                        PipeBarrier<PIPE_ALL>(); Cast(xy,h,RoundMode::CAST_NONE,2*bulk);
                    } else {
                        GlobalTensor<float> g; g.SetGlobalBuffer(reinterpret_cast<__gm__ float*>(a.x));
                        DataCopy(xy,g[2*st],2*bulk);
                    }
                }
                PipeBarrier<PIPE_ALL>();
                for (int j=bulk;j<len;++j) {
                    float u,v,w; RadiusLoadPoint<2,FP16>(a.x,st+j,u,v,w);
                    xy.SetValue(2*j,u); xy.SetValue(2*j+1,v);
                }
                int al=(len+63)&~63;
                PipeBarrier<PIPE_ALL>();
#ifdef RADIUS_NATIVE_AND
                Sub(delta,xy,query,(uint64_t)64,(uint8_t)(al/32),{1,1,0,8,8,0}); PipeBarrier<PIPE_V>();
                Mul(delta,delta,delta,2*al); PipeBarrier<PIPE_V>();
                PairReduceSum(sums,delta,al/32,64,1,1,8);
#else
                for (int j=0;j<len;++j) { float u=xy.GetValue(2*j)-x,v=xy.GetValue(2*j+1)-y; sums.SetValue(j,u*u+v*v); }
#endif
                PipeBarrier<PIPE_V>(); CompareScalar(mask,sums,a.r2,CMPMODE::LE,al); PipeBarrier<PIPE_ALL>();
                auto words=mask.ReinterpretCast<int64_t>();
                for (int base=0;base<len && count<k;base+=64) {
                    uint64_t bits=(uint64_t)words.GetValue(base/64);
                    int id0=st+base;
                    if (id0<lo) { bits&=(~0ull)<<(lo-id0); }
                    if (len-base<64) { bits&=(1ull<<(len-base))-1; }
                    if (a.ignSame && i>=id0 && i<id0+64) { bits&=~(1ull<<(i-id0)); }
                    while (bits && count<k) {
                        out.SetValue(count,i); out.SetValue(128+count,id0+__builtin_ctzll(bits));
                        ++count; bits&=bits-1;
                    }
                }
                PipeBarrier<PIPE_ALL>();
            }
        }
        PipeBarrier<PIPE_ALL>();
        if (whole) {
            DataCopy(g0[i*k],out,k); DataCopy(g1[i*k],out[128],k); PipeBarrier<PIPE_ALL>();
        } else {
            for (int j=0;j<k;++j) { RadiusPut(a.o0,a.o1,i*k+j,out.GetValue(j),out.GetValue(128+j),a0,b0,a1,b1); }
        }
    }
    return true;
}
