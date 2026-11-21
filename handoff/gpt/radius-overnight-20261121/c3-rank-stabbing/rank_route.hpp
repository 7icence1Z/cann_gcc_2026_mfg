#pragma once
// Portable, CPU-only fixed-memory model. No Ascend API or SIMD lowering assumed.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <limits>

namespace radius_rank {
constexpr unsigned NB=2048, CAP=128, QMAX=64, B=32;
using Point=std::array<uint16_t,2>;
inline bool finite(uint16_t w){return (w&0x7c00)!=0x7c00;}
inline unsigned rank(uint16_t w){return (w&0x8000)?(0xffffu-w):(0x8000u+w);}
inline uint16_t unrank(unsigned t){return uint16_t(t<0x8000?(0xffffu-t):(t-0x8000u));}
inline float val(uint16_t h){
    int e=(h>>10)&31, f=h&1023;
    if(e==31){
        if(f) return std::numeric_limits<float>::quiet_NaN();
        return (h&0x8000)?-std::numeric_limits<float>::infinity():std::numeric_limits<float>::infinity();
    }
    float a=e?std::ldexp(float(f+1024),e-25):std::ldexp(float(f),-24);
    return (h&0x8000)?-a:a;
}
inline float dist(Point x,Point y){
    float a=val(x[0])-val(y[0]), b=val(x[1])-val(y[1]);
    return a*a+b*b;
}
struct Counters { unsigned x_ranks=0, axis_tests=0, probes=0, events=0, passed=0; };
struct Router {
    std::array<std::array<uint16_t,2>,NB> ranks{};
    std::array<std::array<uint64_t,B>,2> masks{};
    std::array<std::array<uint16_t,CAP>,QMAX> lists{};
    std::array<uint16_t,QMAX> size{};
    uint64_t dense=0;
    // Abort: no output affected; counters still report already-spent work.
    bool build(const Point* x,unsigned n,const Point* q,unsigned nq,float r2,
               unsigned event_limit,Counters& c) {
        if(!n||n>NB||!nq||nq>QMAX||!std::isnormal(r2)||r2<0) return false;
        for(unsigned i=0;i<nq;i++)for(unsigned a=0;a<2;a++)if(!finite(q[i][a]))return false;
        std::array<unsigned,2> lo{65535,65535},hi{},step{1,1},shift{};
        for(unsigned j=0;j<n;j++){
            if(!finite(x[j][0])||!finite(x[j][1]))return false;
            for(unsigned a=0;a<2;a++){
                unsigned p=rank(x[j][a]); ranks[j][a]=p;
                lo[a]=std::min(lo[a],p); hi[a]=std::max(hi[a],p);
            }
            ++c.x_ranks;
        }
        for(unsigned a=0;a<2;a++){
            while(step[a]*B<=hi[a]-lo[a]){step[a]*=2; ++shift[a];}
            masks[a].fill(0);
            for(unsigned cell=0;cell<=(hi[a]-lo[a])/step[a];cell++){
                unsigned start=lo[a]+cell*step[a];
                float L=val(unrank(start)),R=val(unrank(std::min(start+step[a]-1,hi[a])));
                for(unsigned i=0;i<nq;i++){
                    const float qq=val(q[i][a]);
                    float d=std::max(0.f,std::max(L-qq,qq-R));
                    if(d*d<=r2)masks[a][cell]|=uint64_t(1)<<i;
                    ++c.axis_tests;
                }
            }
        }
        size.fill(0);
        dense=0;
        const uint64_t all=nq==64?UINT64_MAX:((uint64_t(1)<<nq)-1);
        for(unsigned j=0;j<n&&dense!=all;j++){
            uint64_t b=(masks[0][(ranks[j][0]-lo[0])>>shift[0]]&
                        masks[1][(ranks[j][1]-lo[1])>>shift[1]])&~dense;
            ++c.probes;
            while(b){
                unsigned i=__builtin_ctzll(b);
                uint64_t bit=uint64_t(1)<<i;
                b^=bit;
                if(++c.events>event_limit)return false;
                if(size[i]==CAP)dense|=bit;
                else lists[i][size[i]++]=j;
            }
        }
        ++c.passed;
        return true;
    }
};
}  // namespace radius_rank
