template<bool FP16>
__aicore__ inline bool RadiusSmallPairs(const RadiusCoreArgs &a,int64_t q0,int64_t q1,
                                         int64_t a0,int64_t b0,int64_t a1,int64_t b1) {
    if (a.n<32 || a.n>2048 || a.m>128 || a.k<=0 || a.k>128 || (a.k&7) ||
        a0 || a1 || b0<a.m*a.k || b1<a.m*a.k ||
        (reinterpret_cast<uint64_t>(a.o0)&63u)) { return false; }
    LocalTensor<float> xy(TPosition::VECCALC,0,4096),delta(TPosition::VECCALC,16384,4096);
    LocalTensor<float> sums(TPosition::VECCALC,32768,2048),query(TPosition::VECCALC,40960,8);
    LocalTensor<uint8_t> mask(TPosition::VECCALC,41024,256);
    LocalTensor<int64_t> out(TPosition::VECCALC,41344,256);
    GlobalTensor<int64_t> row0,row1; row0.SetGlobalBuffer(a.o0); row1.SetGlobalBuffer(a.o1);
    const int k=(int)a.k;
    int bulk=(int)a.n & ~(FP16?7:3);
    if (FP16) {
        auto h=delta.ReinterpretCast<half>(); GlobalTensor<half> g;
        g.SetGlobalBuffer(reinterpret_cast<__gm__ half*>(a.x));
        DataCopy(h,g[0],2*bulk); PipeBarrier<PIPE_ALL>(); Cast(xy,h,RoundMode::CAST_NONE,2*bulk);
    } else {
        GlobalTensor<float> g; g.SetGlobalBuffer(reinterpret_cast<__gm__ float*>(a.x));
        DataCopy(xy,g[0],2*bulk);
    }
    PipeBarrier<PIPE_ALL>();
    for (int j=bulk;j<a.n;++j) {
        float x,y,z; RadiusLoadPoint<2,FP16>(a.x,j,x,y,z);
        xy.SetValue(2*j,x); xy.SetValue(2*j+1,y);
    }
    int b=0;
    for (int64_t i=q0;i<q1;++i) {
        while (b+1<a.by && a.py[b+1]<=i) { ++b; }
        int lo=a.seg && b<a.bx ? (int)a.px[b] : 0;
        int hi=!a.seg ? (int)a.n : b<a.bx ? (int)a.px[b+1] : 0;
        Duplicate(out.ReinterpretCast<int32_t>(),(int32_t)-1,4*k);
        if (a.r>0 && hi>lo) {
            float x,y,z; RadiusLoadPoint<2,FP16>(a.y,i,x,y,z);
            for (int t=0;t<8;t+=2) { query.SetValue(t,x); query.SetValue(t+1,y); }
            int start=lo&~63;
            int al=(hi-start+63)&~63;
            PipeBarrier<PIPE_ALL>();
#ifdef RADIUS_NATIVE_PAIRS
            Sub(delta,xy[2*start],query,(uint64_t)64,(uint8_t)(al/32),{1,1,0,8,8,0});
            PipeBarrier<PIPE_V>();
            Mul(delta,delta,delta,2*al); PipeBarrier<PIPE_V>();
            PairReduceSum(sums,delta,al/32,64,4,1,8);
#else
            for (int j=0;j<al;++j) {
                float dx=xy.GetValue(2*(start+j))-x,dy=xy.GetValue(2*(start+j)+1)-y;
                sums.SetValue(j,dx*dx+dy*dy);
            }
#endif
            PipeBarrier<PIPE_V>(); CompareScalar(mask,sums,a.r2,CMPMODE::LE,al); PipeBarrier<PIPE_ALL>();
            auto words=mask.ReinterpretCast<int64_t>();
            int cnt=0;
            for (int base=start;base<hi && cnt<k;base+=64) {
                uint64_t bits=(uint64_t)words.GetValue((base-start)/64);
                if (base<lo) { bits &= (~0ull)<<(lo-base); }
                if (hi-base<64) { bits &= (1ull<<(hi-base))-1; }
                if (a.ignSame && i>=base && i<base+64) { bits &= ~(1ull<<(i-base)); }
                while (bits && cnt<k) {
                    int id=base+__builtin_ctzll(bits);
                    out.SetValue(cnt,i); out.SetValue(k+cnt,id); ++cnt;
                    bits &= bits-1;
                }
            }
        }
        PipeBarrier<PIPE_ALL>(); DataCopy(row0[i*k],out,k); DataCopy(row1[i*k],out[k],k);
        PipeBarrier<PIPE_ALL>();
    }
    return true;
}

