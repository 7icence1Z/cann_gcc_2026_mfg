// Standalone binary32 CPU model. No Ascend instructions or device timing.
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>
#include <random>
#include <string>
#include <vector>
using P=std::array<float,3>;
using Row=std::vector<int64_t>;
using Out=std::array<Row,2>;
enum class Way{Dense,Prefix,Cert};
struct Cost{uint64_t lanes=0, stages=0, boxes=0, all=0, uncertain=0, direct=0, scalarTerms=0, buildPts=0, buildCmps=0, hits=0;};
constexpr int NB=2048, Prefix=128, Leaf=32;
struct Box{P lo,hi; bool finite=true;};
static bool good(P a,int d){for(int z=0;z<d;++z)if(!std::isfinite(a[z]))return false;return true;}
static float sq(float a){return a*a;}
static float dist(P p,P q,int d){float s=sq(p[0]-q[0])+sq(p[1]-q[1]);return d==3?s+sq(p[2]-q[2]):s;}
static Box box(const std::vector<P>& x,int beg,int end,int d,Cost& c){
  assert(beg<end);
  Box b{x[beg],x[beg],good(x[beg],d)};
  for(int i=beg+1;i<end;++i){b.finite=b.finite&&good(x[i],d);
    for(int a=0;a<d;++a){b.lo[a]=std::min(b.lo[a],x[i][a]);b.hi[a]=std::max(b.hi[a],x[i][a]);}}
  c.buildPts+=end-beg;c.buildCmps+=uint64_t(end-beg-1)*2*d;return b;
}
// Exact baseline-order bound. Upper only in production sketch: ambiguous never
// changes membership; force fallback before touching any output from pending run.
static float upper(const Box& b,P q,int d){
  P h{}; for(int a=0;a<d;++a)h[a]=std::max(sq(b.lo[a]-q[a]),sq(b.hi[a]-q[a]));
  float s=h[0]+h[1];return d==3?s+h[2]:s;
}
static int pad(int n){return ((n+63)/64)*64;}
static Out run(const std::vector<P>& x,const std::vector<P>& y,int d,int k,float r,bool self,Way w,Cost& c){
  int n=int(x.size()),m=int(y.size());float r2=sq(r);Out out{Row(m*k,-1),Row(m*k,-1)};
  std::vector<int> used(m);
  for(int base=0;base<n;base+=NB){
    int end=std::min(base+NB,n),cut=std::min(base+Prefix,end),leaves=(cut-base+Leaf-1)/Leaf;
    int live=0;for(int u:used)live+=u<k;if(!live)break;
    std::array<Box,Prefix/Leaf> b{};
    bool enabled=w==Way::Cert&&live>=16&&end-base>=Prefix&&std::isnormal(r2)&&r2>0;
    if(enabled)for(int h=0;h<leaves;++h)b[h]=box(x,base+h*Leaf,std::min(cut,base+(h+1)*Leaf),d,c);
    for(int i=0;i<m;++i){
      if(used[i]>=k)continue;
      auto put=[&](int j){if((!self||j!=i)&&used[i]<k){int p=i*k+used[i]++;out[0][p]=i;out[1][p]=j;++c.hits;}};
      auto exact=[&](int a,int z){if(z<=a||used[i]==k)return;
        c.lanes+=pad(z-a);++c.stages;for(int j=a;j<z&&used[i]<k;++j)if(dist(x[j],y[i],d)<=r2)put(j);};
      if(w==Way::Dense){exact(base,end);continue;}
      int next=base;
      if(enabled&&good(y[i],d)){
        for(int h=0;h<leaves&&used[i]<k;++h){
          ++c.boxes;c.scalarTerms+=2*d;int z=std::min(cut,next+Leaf);
          if(!b[h].finite||!(upper(b[h],y[i],d)<=r2)){++c.uncertain;break;}
          ++c.all;
          for(int j=next;j<z&&used[i]<k;++j)put(j);
          next=z;
        }
        if(used[i]==k)++c.direct;
      }
      // The first uncertified run and the remainder of the exact prefix are one
      // operation, not four leaf launches. Aligned producer views are a device gate.
      exact(next,cut);
      exact(cut,end);
    }
  }
  return out;
}
// Independent scalar oracle: no prefixes/certificates; first K by original j.
static Out oracle(const std::vector<P>&x,const std::vector<P>&y,int d,int k,float r,bool self){
  Out out{Row(y.size()*k,-1),Row(y.size()*k,-1)};
  for(size_t i=0;i<y.size();++i){
    int k0=0;for(size_t j=0;j<x.size()&&k0<k;++j){
      if(self&&i==j)continue;
      float a=x[j][0]-y[i][0],b=x[j][1]-y[i][1],s=a*a+b*b;
      if(d==3){float t=x[j][2]-y[i][2];s+=t*t;}
      if(s<=r*r){size_t off=i*k+k0++;out[0][off]=i;out[1][off]=j;}
    }
  }return out;
}
int main(){
  std::uniform_real_distribution<float> u(-1,1);
  std::cout<<"D,k,Q,fixture,dense,prefix,cert,prefix_stages,cert_stages,boxes,scalar_terms,build_pts,build_comparisons,cert_retired,hits\n";
  uint64_t qs=0;
  for(int d:{2,3})for(int k:{1,7,32,33,64,129})for(int q:{8,64,256})
  for(std::string name:{"ordered","shuffled","one_outlier","uniform_mid","uniform_sparse","empty","exact_boundary","nonfinite","partial","late_tile"}){
    // Same multiset for ordered/shuffled; deliberate only overwrite for outliers.
    std::mt19937 rng(650213+d*5001+k*151+q);
    int n=name=="partial"?129:2177;
    std::vector<P>x(n),y(q);
    for(P& p:x)for(float& e:p)e=u(rng);
    for(P& p:y)for(float& e:p)e=u(rng)*.015f;
    float r=.25f;
    if(name=="ordered"||name=="shuffled"||name=="one_outlier"){
      for(int i=0;i<n;++i)for(int a=0;a<d;++a)x[i][a]=(i<256? .05f:1.0f)*u(rng);
      if(name=="shuffled")std::shuffle(x.begin(),x.end(),rng);
      if(name=="one_outlier"){
        for(int i=256;i<n;++i)for(int a=0;a<d;++a)x[i][a]*=.05f;
        for(int i=31;i<n;i+=32)x[i][0]=1.0f;
      }
    }else if(name=="uniform_mid"){r=1.1f;}
    else if(name=="uniform_sparse"){r=.06f;for(P& p:y)for(float& e:p)e=u(rng);}
    else if(name=="empty"){for(P& p:x)p[0]=2;}
    else if(name=="exact_boundary"||name=="nonfinite"){
      for(P& p:y)p={0,0,0};
      for(int j=0;j<n;++j){
        float a=j<96?r:(j%2? std::nextafter(r,0.f):std::nextafter(r,1.f));
        x[j]={a,0,0};
      }
      if(name=="nonfinite"){x[31][1]=std::numeric_limits<float>::quiet_NaN();y[1][0]=std::numeric_limits<float>::infinity();}
    }else if(name=="late_tile"){for(int j=0;j<n;++j)x[j]=(j<2048?P{2,0,0}:P{0,0,0});}
    bool self=(k!=33);
    auto expected=oracle(x,y,d,k,r,self);
    Cost a,p,b;
    assert(run(x,y,d,k,r,self,Way::Dense,a)==expected);
    assert(run(x,y,d,k,r,self,Way::Prefix,p)==expected);
    assert(run(x,y,d,k,r,self,Way::Cert,b)==expected);
    assert(b.lanes<=p.lanes&&b.stages<=p.stages);
    std::cout<<d<<','<<k<<','<<q<<','<<name<<','<<a.lanes<<','<<p.lanes<<','<<b.lanes
      <<','<<p.stages<<','<<b.stages<<','<<b.boxes<<','<<b.scalarTerms<<','<<b.buildPts<<','<<b.buildCmps
      <<','<<b.direct<<','<<b.hits<<'\n';
    qs+=q;
  }
  std::cerr<<"PASS 360 fixtures; "<<qs<<" queries per arm; all three two-row outputs match\n";
}
