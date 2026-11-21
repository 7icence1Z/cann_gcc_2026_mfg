// Host-only mirror of A/B/C off-Judge microbench; not an AscendC package.
#include "../half_key_bits/half_key.h"
#include <array>
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include <random>
#include <cmath>

struct XY { float x,y; };
struct Box { float lo[2],hi[2]; };
constexpr int N=2048, Q=8, MAXP=32, P=64, SPAN=512;
struct Axis {
    int lo=0, hi=-1;
    uint16_t at[SPAN]{};
    uint16_t get(int x) const { return x>=lo&&x<=hi ? at[x-lo] : 0; }
};
struct Pages {
    alignas(256) uint32_t off[MAXP][P]{};
    int head[Q], tail[Q], next[MAXP], len[MAXP]{}, used=0;
    Pages() { std::fill_n(head,Q,-1); std::fill_n(tail,Q,-1); std::fill_n(next,MAXP,-1); }
    bool put(int c, uint32_t byteoff) {
        int t=tail[c];
        if(t<0 || len[t]==P) {
            if(used==MAXP) return false;
            if(t<0) head[c]=used; else next[t]=used;
            tail[c]=t=used++;
        }
        off[t][len[t]++]=byteoff;
        return true;
    }
};
struct Output {
    uint64_t stream=0,masks=0;
    uint32_t offsets=0;
    bool ready=false;
};
uint32_t bits(float f) { uint32_t b; std::memcpy(&b,&f,4); return b; }
float bound(XY p,Box b) {
    float a=p.x-std::max(b.lo[0],std::min(b.hi[0],p.x));
    float c=p.y-std::max(b.lo[1],std::min(b.hi[1],p.y));
    return a*a+c*c;
}
bool axes(Axis &x, Axis &y, int e, const std::array<Box,Q>& b) {
    int k[2][Q]{};
    for(int dim=0;dim<2;++dim){
        Axis &a=dim==0?x:y;
        int l=1<<25,h=-(1<<25);
        for(int q=0;q<Q;++q){
            int32_t p0,p1;
            if(!radius_half_key(bits(b[q].lo[dim]),e,p0)||!radius_half_key(bits(b[q].hi[dim]),e,p1))return false;
            k[dim][q]=radius_full_cell(p0);
            if(k[dim][q]!=radius_full_cell(p1))return false;
            l=std::min(l,2*k[dim][q]-1);h=std::max(h,2*k[dim][q]+2);
        }
        if(h-l+1>SPAN)return false;
        a.lo=l;a.hi=h;
        for(int q=0;q<Q;++q)for(int p=2*k[dim][q]-1;p<=2*k[dim][q]+2;++p)a.at[p-l]|=uint16_t(1u<<q);
    }
    return true;
}
template<int Mode> Output run(const std::array<XY,N>& p,const std::array<Box,Q>& b,float r2,
                             std::array<std::vector<uint32_t>,Q>& observed) {
    Output out; Axis x,y; Pages pages; int32_t e=0;
    bool valid=true;
    if constexpr(Mode>=1) valid=radius_half_exponent(bits(r2),e)&&axes(x,y,e,b);
    for(int i=0;i<N;++i){
        const uint32_t px=bits(p[i].x),py=bits(p[i].y);
        out.stream+=uint64_t(px)+(uint64_t(py)<<1);
        if constexpr(Mode>=1) {
            if(!valid) continue;
            int32_t a,c;
            if(!radius_half_key(px,e,a)||!radius_half_key(py,e,c)){valid=false;continue;}
            uint16_t m=x.get(a)&y.get(c);
            assert((m==0 || __builtin_popcount((unsigned)m)<=4));
            out.masks+=uint64_t(i+1)*m;
            if constexpr(Mode>=2)for(int q=0;q<Q&&m;++q){
                if((m&(1u<<q))&&bound(p[i],b[q])<=r2){
                    if(!pages.put(q,uint32_t(i)*8u)){valid=false;break;}
                }
            }
        }
    }
    if(!valid)return out;
    if constexpr(Mode>=1) {
        if constexpr(Mode>=2)for(int q=0;q<Q;++q)for(int j=pages.head[q];j>=0;j=pages.next[j]){
            assert(reinterpret_cast<uintptr_t>(pages.off[j])%256==0);
            for(int k=0;k<pages.len[j];++k){observed[q].push_back(pages.off[j][k]);++out.offsets;}
        }
    }
    out.ready=true;
    return out;
}
int main(){
    std::mt19937 g(64537);
    int pass=0,fail=0; uint64_t entries=0;
    for(int rep=0;rep<128;++rep){
        std::array<XY,N> p{};std::array<Box,Q>b{};
        const bool cluster=(rep%4==0), chain=(rep%4==1);
        for(auto& s:p)s={float(int(g()%801)-400)*.5f,float(int(g()%801)-400)*.5f};
        for(int q=0;q<Q;++q){float a=24.f*q-83.f;b[q]={{a,a},{a,a}};}
        if(chain)for(int i=0;i<160;++i)p[i]={-83.f,-83.f};
        if(cluster){
            p.fill({0,0});
            for(int j=0;j<4;++j){
                const float x=j&1 ? .5f : -.5f, y=j&2 ? .5f : -.5f;
                b[j]={{x,y},{x,y}};
            }
            for(int j=4;j<Q;++j){ const float a=64.f+24.f*j; b[j]={{a,a},{a,a}}; }
        }
        std::array<std::vector<uint32_t>,Q> got;
        auto a=run<0>(p,b,36.f,got), x=run<1>(p,b,36.f,got), y=run<2>(p,b,36.f,got);
        assert(a.ready&&x.ready&&a.stream==x.stream&&x.stream==y.stream);
        if(cluster){assert(!y.ready);for(auto &g:got)assert(g.empty());++fail;continue;}
        assert(y.ready&&x.masks==y.masks);
        uint32_t n=0;
        for(int q=0;q<Q;++q){
            std::vector<uint32_t>w;
            for(int j=0;j<N;++j) if(bound(p[j],b[q])<=36.f)w.push_back(j*8u);
            assert(w==got[q]);n+=w.size();
        }
        assert(n==y.offsets); entries+=n;++pass;
    }
    std::printf("tiles with exact retained page output=%d; overflow fallback=%d; verified byte offsets=%llu\n",pass,fail,(unsigned long long)entries);
}
