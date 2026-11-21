#ifndef RADIUS_OWNER_GROUPS_HPP
#define RADIUS_OWNER_GROUPS_HPP
#include <cstdint>
#include <cmath>
#include <limits>
#include <algorithm>

// Portable reference for scalar metastore and math. Not an Ascend kernel or API.
// Keep owner-local row IDs, not coordinate or reference-point reorder.
namespace radius_qbox {
constexpr int MaxOwner=512,MaxBucket=64,MaxGroupRows=64;
template<int D> struct Buckets {
    int16_t head[MaxBucket],next[MaxOwner];
    uint16_t prefix[MaxOwner];
    int16_t n=0;

    // Consume one owner array in row-major layout. False: use original route.
    bool build(const float* y,int count,float width) {
        n=0;
        if(!y||count<1||count>MaxOwner||!std::isfinite(width)||width<=0) return false;
        float lo[D],hi[D],scale[D];
        for(int c=0;c<D;++c) lo[c]=hi[c]=y[c];
        for(int i=0;i<count;++i)for(int c=0;c<D;++c) {
            const float a=y[i*D+c];
            if(!std::isfinite(a)||std::fabs(a)>0x1p60f) return false;
            lo[c]=std::min(lo[c],a);hi[c]=std::max(hi[c],a);
        }
        for(int c=0;c<D;++c) {
            const float span=hi[c]-lo[c];
            scale[c]=1.0f/std::max(width,.25f*span);
            if(!std::isfinite(scale[c])) return false;
        }
        std::fill(head,head+MaxBucket,int16_t(-1));
        for(int i=0;i<count;++i){
            unsigned key=0;
            for(int c=0;c<D;++c) {
                const float z=(y[i*D+c]-lo[c])*scale[c];
                // Clamp before the FP32→integer conversion.
                if(!std::isfinite(z)) return false;
                const unsigned bin=(z>=3.0f)?3u:static_cast<unsigned>(std::max(0.f,z));
                key|=bin<<(2*c);
            }
            next[i]=head[key];head[key]=static_cast<int16_t>(i);
        }
        n=static_cast<int16_t>(count);
        return true;
    }
    template<class F> void for_groups(F f) {
        if(n==0) return;
        int p=0;
        for(int16_t h:head) {
            int from=p;
            for(;h>=0;h=next[h]) {
                prefix[p++]=static_cast<uint16_t>(h);
                if(p-from==MaxGroupRows){f(prefix+from,p-from);from=p;}
            }
            if(from<p)f(prefix+from,p-from);
        }
    }
};

template<int D> float distance(const float* x,const float* y) {
    float s=0.f;
    for(int i=0;i<D;++i){const float d=x[i]-y[i];s=s+d*d;}
    return s;
}
template<int D> float bound(const float* x,const float* lo,const float* hi) {
    float s=0.f;
    for(int i=0;i<D;++i){
        const float neg=std::max(-(x[i]-lo[i]),0.f);
        const float pos=std::max(x[i]-hi[i],0.f);
        const float d=neg+pos; // at most one term nonzero
        s=s+d*d;
    }
    return s;
}
}
#endif
