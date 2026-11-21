#include "half_key.h"
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <random>

static float u2f(uint32_t u) { float x; std::memcpy(&x,&u,sizeof(x)); return x; }
static uint32_t f2u(float x) { uint32_t u; std::memcpy(&u,&x,sizeof(u)); return u; }
int main(){
    int er=0, es=0, edge=0, samples=0, legal=0;
    auto one=[&](uint32_t a,int e){
        const double exact=std::ldexp((double)u2f(a),-e);
        int32_t k=77777;
        const bool allow=std::isfinite(exact)&&std::fabs(exact)<=1048576.;
        assert(radius_half_key(a,e,k)==allow);
        if(allow) {
            assert(k==(int32_t)std::floor(exact));
            assert(radius_full_cell(k)==(int32_t)std::floor(exact/2.));
            ++legal;
        } else assert(k==77777);
        ++samples;
    };
    for(uint32_t u=0;u<=255;++u) for(uint32_t f:{0u,1u,0x400000u,0x7fffffu}) for(uint32_t sign:{0u,0x80000000u}){
        const uint32_t a=sign | (u<<23) | f;
        int32_t e=100;
        const bool ok=radius_half_exponent(a,e);
        const bool want=(sign==0u&&u>0&&u<253);
        assert(ok==want);
        if(ok) {
            const double r2=u2f(a);
            assert(std::ldexp(1.,2*e)>r2);
            assert(std::ldexp(1.,2*(e-1))<=r2);
            ++er;
        }
        ++es;
    }
    for(int e=-63;e<=63;++e){
        for(uint32_t top:{0u,1u,0x007fffffu,0x00800000u,0x00800001u,
                          0x7f7fffffu,0x7f800000u,0x7fc00000u}) for(uint32_t sign:{0u,0x80000000u}) {
            one(top|sign,e); ++edge;
        }
        for(float k:{-1048576.f,-9.f,-2.f,-1.f,-0.f,0.f,1.f,2.f,9.f,1048576.f}){
            const float x=std::ldexp(k,e);
            for(float t:{std::nextafter(x,-INFINITY),x,std::nextafter(x,INFINITY)}){
                one(f2u(t),e); ++edge;
            }
        }
    }
    std::mt19937 g(2471);
    for(size_t i=0;i<2000000;++i)one(g(),(int)(g()%127)-63);
    std::printf("r2 checks=%d admitted=%d; edge keys=%d; total keys=%d accepted=%d; mismatches=0\n",es,er,edge,samples,legal);
}
