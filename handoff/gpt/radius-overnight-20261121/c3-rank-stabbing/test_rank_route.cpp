#include "rank_route.hpp"
#include <cassert>
#include <iostream>
#include <random>
#include <vector>

int main(){
    using namespace radius_rank;
    std::mt19937 rng(397200);
    for(unsigned w=0;w<65536;w++)assert(unrank(rank(w))==w);
    uint64_t qs=0;unsigned admitted=0,reverted=0,dense=0;
    for(unsigned n:{1,129,2047,2048}) for(unsigned nq:{1,30,64})
    for(unsigned i=0;i<12;i++) {
        std::vector<Point>x(n),y(nq);
        for(auto& v:x)for(auto& u:v)do{u=rng();}while(!finite(u));
        for(auto& v:y)for(auto& u:v)do{u=rng();}while(!finite(u));
        for(unsigned q=0;q<std::min(n,nq);q++)y[q]=x[q];
        if(i%3==1){for(unsigned j=0;j<n;j++)x[j]=j%2?Point{0,0}:Point{0x8000,0};}
        if(i%6==4){y[0][0]=0x7e00;}
        float r2=i%3==0?.0004f:i%3==1?1.f:1.0e9f;
        for(unsigned budget:{0,64,8192,1'000'000}){
            Router r;
            Counters c;
            const bool ok=r.build(x.data(),n,y.data(),nq,r2,budget,c);
            admitted+=ok;reverted+=!ok;
            for(unsigned q=0;q<nq;q++){
                std::vector<unsigned> baseline,out;
                const bool fallback=!ok || bool((r.dense>>q)&1);
                dense+=fallback;
                for(unsigned j=0;j<n&&baseline.size()<64;j++)
                    if(j!=q&&dist(x[j],y[q])<=r2)baseline.push_back(j);
                unsigned m=fallback?n:r.size[q];
                unsigned prev=0;
                for(unsigned k=0;k<m&&out.size()<64;k++){
                    unsigned j=fallback?k:r.lists[q][k];
                    assert(j<n&&(k==0||j>prev));
                    prev=j;
                    if(j!=q&&dist(x[j],y[q])<=r2)out.push_back(j);
                }
                assert(baseline==out);
                ++qs;
            }
        }
    }
    std::cout<<"PASS "<<qs<<" query results, "<<admitted<<" admitted, "<<reverted
             <<" whole-fallback tiles, "<<dense<<" baseline queries, 65536 rank inversions\n";
}
