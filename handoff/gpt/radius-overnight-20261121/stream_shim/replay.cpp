#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <utility>
#include <vector>
#include "shim2dt.h"
using namespace AscendC;
constexpr uint32_t MaxN=2048, Plane=8192, Table=0, Off=8192, Carrier=16384,
                   Index=24576, Sel=32768, Mask=40960, End=41280;
static_assert(End<188u*1024 && !(End%64) && Plane==MaxN*4);
template<class T> LocalTensor<T> at(uint32_t off, uint32_t n=MaxN) {
    return LocalTensor<T>(TPosition::VECCALC, off, n);
}
template<class To,class From> To bits(From v) {
    static_assert(sizeof(To)==sizeof(From)); To out; std::memcpy(&out,&v,sizeof(out)); return out;
}
constexpr float kLive=-0x1.000002p+0f;
using Row=std::pair<uint32_t,uint16_t>;
// Test both shim bit conventions. Target should choose exactly one after a device witness.
uint32_t first(uint32_t w) {
    assert(w);
#if defined(PORTABLE_BITS)
    uint32_t n=0;
    for (uint32_t k=16;k;k>>=1) {
#ifdef SHIM_GMASK_MSB
        if (!(w>>(32-k))) { w<<=k; n+=k; }
#else
        if (!(w&((1u<<k)-1u))) { w>>=k; n+=k; }
#endif
    }
    return n;
#elif defined(SHIM_GMASK_MSB)
    return uint32_t(__builtin_clz(w));
#else
    return uint32_t(__builtin_ctz(w));
#endif
}
void walk_bitmap(LocalTensor<uint32_t> bitmap, LocalTensor<float> carr, uint32_t n,
                 std::vector<Row>& out) {
    const uint32_t words=(n+31)/32;
    for (uint32_t wi=0;wi<words;wi++) {
        uint32_t w=bitmap.GetValue(wi);
        const uint32_t rem=n&31u;
        if (wi+1==words && rem) {
#ifdef SHIM_GMASK_MSB
            w&=UINT32_MAX<<(32-rem);
#else
            w&=UINT32_MAX>>(32-rem);
#endif
        }
        while(w) {
            const uint32_t i=first(w);
#ifdef SHIM_GMASK_MSB
            w^=0x80000000u>>i;
#else
            w&=w-1u;
#endif
            const uint32_t j=32*wi+i;
            assert(j<n);
            const uint16_t v=uint16_t(bits<uint32_t>(carr.GetValue(j)));
            assert(v && (out.empty() || j>out.back().first));
            out.emplace_back(j,v);
        }
    }
}
int main() {
    auto tbl=at<float>(Table); auto carr=at<float>(Carrier);
    auto off=at<uint32_t>(Off); auto ix=at<int32_t>(Index);
    auto sel=at<int32_t>(Sel); auto mask=at<uint8_t>(Mask,End-Mask);
    for (uint32_t w=0;w<65536;w++) {
        const float f=bits<float>(0xbf800000u|w);
        assert((f<=kLive)==(w!=0) && uint16_t(bits<uint32_t>(f))==w);
    }
    for (uint32_t j=0;j<MaxN;j++) ix.SetValue(j,int32_t(j*8));
    uint64_t total=0, kept=0; unsigned checks=0;
    for (uint32_t mode=0;mode<4;mode++) for (uint32_t n=0;n<=MaxN;n++) {
        for(uint32_t j=0;j<MaxN;j++) {
            const unsigned w=mode==0?0u:mode==1?((j%23==22)?(1u<<(j%16)):0u):
                             mode==2?1u+((j*2681u+n)%65535u):((j*2993u+n)&65535u);
            tbl.SetValue(j,bits<float>(0xbf800000u|w));
            off.SetValue(j,4u*(MaxN-1-j));
            carr.SetValue(j,kLive); // intentionally live padded lanes
            sel.SetValue(j,-1);
        }
        if(n) Gather(carr,tbl,off,0u,n);
        PipeBarrier<PIPE_ALL>();
        // Scalar control and independent expected enumeration from original table words.
        std::vector<Row> a,b,c,oracle;
        auto before=g_n_get;
        for(uint32_t j=0;j<n;j++) {
            auto w=uint16_t(bits<uint32_t>(carr.GetValue(j)));
            if(w) a.emplace_back(j,w);
        }
        assert(g_n_get-before==n);
        uint64_t count=0;
        if(n) {
            CompareScalar(mask,carr,kLive,CMPMODE::LE,(n+63u)&~63u);
            PipeBarrier<PIPE_V>();
            GatherMask(sel,ix,mask.ReinterpretCast<uint32_t>(),true,n,{1,1,0,0},count);
            PipeBarrier<PIPE_ALL>();
        }
        assert(count<=n);
        before=g_n_get;
        for(uint32_t i=0;i<count;i++) {
            const auto byte=sel.GetValue(i);
            assert(byte>=0 && byte%8==0 && uint32_t(byte/8)<n);
            const uint32_t j=uint32_t(byte/8);
            const uint16_t w=uint16_t(bits<uint32_t>(carr.GetValue(j)));
            assert(w && (b.empty() || j>b.back().first));
            b.emplace_back(j,w);
        }
        assert(g_n_get-before==2*int64_t(count));
        before=g_n_get;
        walk_bitmap(mask.ReinterpretCast<uint32_t>(),carr,n,c);
        assert(g_n_get-before==(n+31)/32+int64_t(count));
        for(uint32_t j=0;j<n;j++) {
            const auto w=uint16_t(bits<uint32_t>(tbl.GetValue(MaxN-1-j)));
            if(w) oracle.emplace_back(j,w);
        }
        assert(a==b && b==c && c==oracle);
        if(count<MaxN) assert(sel.GetValue(count)==-1);
        checks++; total+=n; kept+=count;
    }
    for (uint32_t j=0;j<MaxN;j++) {
        for (uint32_t k=0;k<MaxN;k++) carr.SetValue(k,k==j?kLive:-1.0f);
        CompareScalar(mask,carr,kLive,CMPMODE::LE,MaxN);
        PipeBarrier<PIPE_ALL>();
        const auto w=mask.ReinterpretCast<uint32_t>();
#ifdef SHIM_GMASK_MSB
        assert(w.GetValue(j/32)==(0x80000000u>>(j&31u)));
#else
        assert(w.GetValue(j/32)==(1u<<(j&31u)));
#endif
        std::vector<Row> actual;
        walk_bitmap(w,carr,MaxN,actual);
        assert(actual.size()==1 && actual[0]==Row(j,1));
    }
    std::printf("carrier_words=65536 one_hots=2048 checked_streams=%u valid_records=%llu selected=%llu\n",
        checks,(unsigned long long)total,(unsigned long long)kept);
}
