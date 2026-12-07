template<int DD,bool FP16>
__aicore__ inline bool RadiusSmallCompact(const RadiusCoreArgs &a,int64_t q0,int64_t q1,
                                          int64_t a0,int64_t b0,int64_t a1,int64_t b1) {
    if (a.n<32 || a.n>2048 || a.m>128 || a.k<8 || a.k>128 || (a.k&7) ||
        a0 || a1 || b0<a.m*a.k || b1<a.m*a.k || ((uint64_t)a.o0&63u)) { return false; }
    constexpr int N=2048;
    const int n=(int)a.n,k=(int)a.k,al=(n+63)&~63;
    LocalTensor<float> serial(TPosition::VECCALC,0,N),raw(TPosition::VECCALC,8192,DD*N);
    LocalTensor<float> planes(TPosition::VECCALC,32768,DD*N),dist(TPosition::VECCALC,57344,N);
    LocalTensor<float> term(TPosition::VECCALC,65536,N),ids(TPosition::VECCALC,73728,N);
    LocalTensor<uint8_t> mask(TPosition::VECCALC,81920,N/8);
    LocalTensor<float> query(TPosition::VECCALC,82944,128);
    LocalTensor<int64_t> out0(TPosition::VECCALC,83968,128),out1(TPosition::VECCALC,84992,128);
    auto offset=ids.ReinterpretCast<uint32_t>();
    int bulk=n&~(FP16?15:7);
    if (FP16) {
        LocalTensor<half> h(TPosition::VECCALC,32768,DD*N);
        GlobalTensor<half> g; g.SetGlobalBuffer(reinterpret_cast<__gm__ half*>(a.x));
        DataCopy(h,g,DD*bulk); PipeBarrier<PIPE_ALL>(); Cast(raw,h,RoundMode::CAST_NONE,DD*bulk);
    } else {
        GlobalTensor<float> g; g.SetGlobalBuffer(reinterpret_cast<__gm__ float*>(a.x));
        DataCopy(raw,g,DD*bulk);
    }
    PipeBarrier<PIPE_ALL>();
    for (int j=bulk;j<n;++j) {
        float pt[3]; RadiusLoadPoint<DD,FP16>(a.x,j,pt[0],pt[1],pt[2]);
        for (int d=0;d<DD;++d) { raw.SetValue(DD*j+d,pt[d]); }
    }
    for (int j=0;j<8;++j) { serial.SetValue(j,(float)j); }
    PipeBarrier<PIPE_ALL>();
    for (int span=8;span<al;span*=2) {
        int take=al-span<span ? al-span : span;
        Adds(serial[span],serial,(float)span,take); PipeBarrier<PIPE_V>();
    }
#ifdef RADIUS_NATIVE_AND
    Muls(term,serial,(float)(DD*4),al); PipeBarrier<PIPE_V>();
    Cast(offset.ReinterpretCast<int32_t>(),term,RoundMode::CAST_RINT,al);
#else
    for (int j=0;j<al;++j) { offset.SetValue(j,4*DD*j); }
#endif
    PipeBarrier<PIPE_ALL>();
    for (int d=0;d<DD;++d) { Gather(planes[d*N],raw,offset,(uint32_t)(4*d),(uint32_t)n); }
    PipeBarrier<PIPE_ALL>();
    GlobalTensor<int64_t> g0,g1; g0.SetGlobalBuffer(a.o0); g1.SetGlobalBuffer(a.o1);
    int b=0;
    for (int64_t i=q0;i<q1;++i) {
        while (b+1<a.by && a.py[b+1]<=i) { ++b; }
        int lo=a.seg && b<a.bx ? (int)a.px[b] : 0;
        int hi=!a.seg ? n : b<a.bx ? (int)a.px[b+1] : 0;
        int count=0;
        if (hi>lo && a.r>0) {
            float pt[3]; RadiusLoadPoint<DD,FP16>(a.y,i,pt[0],pt[1],pt[2]);
            int start=lo&~63,width=(hi-start+63)&~63;
            for (int d=0;d<DD;++d) {
                auto dest=d?term:dist;
                Adds(dest,planes[d*N+start],-pt[d],width); PipeBarrier<PIPE_V>();
                Mul(dest,dest,dest,width); PipeBarrier<PIPE_V>();
                if (d) { Add(dist,dist,term,width); PipeBarrier<PIPE_V>(); }
            }
            CompareScalar(mask,dist,a.r2,CMPMODE::LE,width); PipeBarrier<PIPE_ALL>();
            auto words=mask.ReinterpretCast<int64_t>();
            if (lo!=start) { words.SetValue(0,(int64_t)((uint64_t)words.GetValue(0)&(~0ull<<(lo-start)))); }
            if (a.ignSame && i>=lo && i<hi) {
                int w=(int)(i-start)/64;
                words.SetValue(w,(int64_t)((uint64_t)words.GetValue(w)&~(1ull<<((i-start)&63))));
            }
            PipeBarrier<PIPE_ALL>(); uint64_t nh=0;
            GatherMask(ids.ReinterpretCast<int32_t>(),serial[start].ReinterpretCast<int32_t>(),mask.ReinterpretCast<uint32_t>(),
                       true,(uint32_t)(hi-start),{1,1,0,0},nh);
            PipeBarrier<PIPE_ALL>(); count=nh<(uint64_t)k ? (int)nh : k;
        }
        int end=(count+7)&~7;
        Duplicate(query,(float)i,k); PipeBarrier<PIPE_ALL>();
        for (int j=count;j<end;++j) { query.SetValue(j,-1.0f); ids.SetValue(j,-1.0f); }
        PipeBarrier<PIPE_ALL>();
        if (end<k) { Duplicate(query[end],-1.0f,k-end); Duplicate(ids[end],-1.0f,k-end); }
        PipeBarrier<PIPE_ALL>();
#ifdef RADIUS_NATIVE_AND
        Cast(out0,query,RoundMode::CAST_RINT,k); Cast(out1,ids,RoundMode::CAST_RINT,k);
#else
        for (int j=0;j<k;++j) { out0.SetValue(j,(int64_t)query.GetValue(j)); out1.SetValue(j,(int64_t)ids.GetValue(j)); }
#endif
        PipeBarrier<PIPE_ALL>(); DataCopy(g0[i*k],out0,k); DataCopy(g1[i*k],out1,k); PipeBarrier<PIPE_ALL>();
    }
    return true;
}
