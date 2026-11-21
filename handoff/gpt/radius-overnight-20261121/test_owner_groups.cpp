#include "owner_groups.hpp"
#include <array>
#include <random>
#include <vector>
#include <cassert>
#include <cstdio>
using namespace radius_qbox;
template<int D> size_t run() {
    size_t checks=0;
    std::mt19937 gen(18496+D);
    std::uniform_real_distribution<float> uniform(-1.f,1.f);
    for(const int n:{1,3,31,32,63,64,65,127,128,255,256,511,512}) {
        std::vector<float> y(size_t(n)*D); for(float& z:y)z=uniform(gen);
        for(const float w:{.03f,.09f,.26f,5.f}) {
            Buckets<D> table;
            assert(table.build(y.data(),n,w));
            std::vector<int> seen(n,0);
            table.for_groups([&](const uint16_t* g,int m){
                assert(m>=1&&m<=64);
                std::array<float,D> lo,hi,x;
                for(int c=0;c<D;++c)lo[c]=hi[c]=y[g[0]*D+c];
                for(int j=0;j<m;++j){
                    assert(g[j]<n);
                    ++seen[g[j]];
                    for(int c=0;c<D;++c){
                        lo[c]=std::min(lo[c],y[g[j]*D+c]);hi[c]=std::max(hi[c],y[g[j]*D+c]);
                    }
                }
                for(int t=0;t<32;++t){
                    for(int c=0;c<D;++c){
                        if(t==0)x[c]=lo[c];
                        else if(t==1)x[c]=hi[c];
                        else if(t==2)x[c]=std::nextafter(lo[c],-INFINITY);
                        else if(t==3)x[c]=std::nextafter(hi[c],INFINITY);
                        else x[c]=uniform(gen);
                    }
                    const float b=bound<D>(x.data(),lo.data(),hi.data());
                    for(int j=0;j<m;++j){
                        assert(b<=distance<D>(x.data(),&y[g[j]*D]));
                        ++checks;
                    }
                }
            });
            for(int i:seen)assert(i==1);
            assert(!table.build(y.data(),n,0));
            const float v=y[0]; y[0]=NAN;
            assert(!table.build(y.data(),n,w));
            y[0]=v;
        }
    }
    return checks;
}
int main(){
    // Do not combine two RNG runs with an unspecified cross-call dependency.
    const size_t a=run<2>(),b=run<3>();
    std::printf("%zu independent claim checks; grouping total %zu B/owner (portable CPU)\n",a+b,sizeof(Buckets<3>));
}
