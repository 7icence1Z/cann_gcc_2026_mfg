from pathlib import Path
import re, subprocess, json, hashlib, sys
sys.stdout.reconfigure(encoding='utf-8')
R=Path(__file__).resolve().parents[1];O=R/'build/v2627_entry_checks';O.mkdir(exist_ok=True)
PRE=r'''
#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <vector>
#include <string>
#include <iostream>
#include <fstream>
#include <algorithm>
#include <set>
#include <map>
#include <random>
#define __aicore__
#define __gm__
using GM_ADDR=uint8_t*;
namespace AscendC { static int64_t bid=0,bn=1; static uint64_t idx_calls=0,num_calls=0;
inline int64_t GetBlockIdx(){++idx_calls;return bid;}
inline int64_t GetBlockNum(){++num_calls;return bn;}
}
'''
HARNESS=r'''
struct Case {int n,m,d,k,bx,by;float r;bool ign,half;std::vector<float>x,y;std::vector<int64_t>px,py;std::string name;};
static uint16_t half_exact(float x){bool s=x<0;float a=s?-x:x;uint16_t u=a==0?0:a==0.5f?0x3800:a==1?0x3c00:a==1.5f?0x3e00:0x4000;return u|(s?0x8000:0);}
static std::vector<int64_t> oracle(const Case& c){std::vector<int64_t> o(2*c.m*c.k,-1);int b=0;for(int i=0;i<c.m;++i){while(b+1<c.by&&c.py[b+1]<=i)++b;if(c.r<=0||b>=c.bx)continue;int z=0;for(int64_t j=c.px[b];j<c.px[b+1]&&z<c.k;++j){if(c.ign&&j==i)continue;float q=0;for(int d=0;d<c.d;++d){float v=c.x[j*c.d+d]-c.y[i*c.d+d];float vv=v*v;q=q+vv;}if(q<=c.r*c.r){o[i*c.k+z]=i;o[c.m*c.k+i*c.k+z]=j;++z;}}}return o;}
int main(int argc,char**argv){std::ofstream examples(argv[1]);std::mt19937 gen(2627);std::vector<Case> cs;
for(bool h:{false,true})for(int d:{2,3})for(int k:{1,3,8,17,32,64})for(auto nm:std::vector<std::pair<int,int>>{{1,1},{2,3},{5,7},{13,9},{41,43}})for(int topology=0;topology<4;++topology)for(int mode=0;mode<4;++mode){
Case c;c.n=nm.first;c.m=nm.second;c.d=d;c.k=k;c.half=h;c.r=mode==0?0.0f:mode==1?1.0f:0.75f;c.ign=mode==3;c.bx=topology==0?1:topology==3?1:3;c.by=topology==0?1:topology==3?4:3;c.name="random";
for(int i=0;i<=c.bx;++i)c.px.push_back(c.n*i/c.bx);for(int i=0;i<=c.by;++i)c.py.push_back(c.m*i/c.by);if(topology==2)c.px[1]=c.px[2];
for(int i=0;i<c.n*d;++i)c.x.push_back(((int)(gen()%9)-4)*0.5f);for(int i=0;i<c.m*d;++i)c.y.push_back(((int)(gen()%9)-4)*0.5f);for(int j=0;j<d;++j)c.y[j]=c.x[j];cs.push_back(c);}
uint64_t runs=0,pass=0,guard_fail=0,coverage_fail=0,line_conflicts=0,kernel_calls=0,init_calls=0,settiling_calls=0;std::map<std::string,uint64_t> bytop;int saved=0;int maxOffset=0;
for(size_t ci=0;ci<cs.size();++ci){const auto&c=cs[ci];auto exp=oracle(c);std::vector<uint16_t>xh,yh;for(float v:c.x)xh.push_back(half_exact(v));for(float v:c.y)yh.push_back(half_exact(v));
RadiusTilingData td{};td.n=c.n;td.m=c.m;td.d=c.d;td.k=c.k;td.bx=c.bx;td.by=c.by;td.isFp16=c.half;td.ignoreSame=c.ign;td.r=c.r;td.r2=c.r>0?c.r*c.r:0;td.spin=0;
std::set<int>bns={1,40,std::min(40,c.m)};for(int bn:bns)for(int off=0;off<64;off+=8){++runs;maxOffset=std::max(off,maxOffset);size_t bytes=exp.size()*8;std::vector<uint8_t>storage(bytes+512);uintptr_t aligned=((uintptr_t)storage.data()+127)&~(uintptr_t)63;uint8_t*out=(uint8_t*)aligned+off;size_t start=out-storage.data();std::fill(storage.begin(),storage.end(),0xA5);std::vector<int>owners(exp.size(),-1);std::map<uintptr_t,std::set<int>> lineOwners;std::vector<int64_t>combined(exp.size(),INT64_MIN);bool guards=true;int missing=0;
AscendC::bn=bn;
for(int bid=0;bid<bn;++bid){std::fill(storage.begin(),storage.end(),0xA5);AscendC::bid=bid;KernelRadius<float> op;op.Init(c.half?(GM_ADDR)xh.data():(GM_ADDR)c.x.data(),c.half?(GM_ADDR)yh.data():(GM_ADDR)c.y.data(),(GM_ADDR)c.px.data(),(GM_ADDR)c.py.data(),out);++init_calls;op.SetTiling(td);++settiling_calls;op.Process();++kernel_calls;
for(size_t z=0;z<storage.size();++z)if((z<start||z>=start+bytes)&&storage[z]!=0xA5)guards=false;
for(size_t z=0;z<exp.size();++z){int64_t val;std::memcpy(&val,out+8*z,8);if((uint64_t)val!=0xA5A5A5A5A5A5A5A5ULL){if(owners[z]!=-1&&owners[z]!=bid)++coverage_fail;owners[z]=bid;combined[z]=val;lineOwners[((uintptr_t)out+8*z)>>6].insert(bid);}}}
for(int own:owners)if(own<0)++missing;if(missing)++coverage_fail;bool lc=false;for(auto&kv:lineOwners)if(kv.second.size()>1)lc=true;if(lc)++line_conflicts;if(!guards)++guard_fail;
bool good=combined==exp&&guards&&missing==0&&!lc;if(good)++pass;else {std::string top=c.bx==1&&c.by==1?"single":c.by>c.bx?"missing":"multi";++bytop[top];if(saved<20 && bn==1 && off==0){examples<<"{\"case\":"<<ci<<",\"n\":"<<c.n<<",\"m\":"<<c.m<<",\"d\":"<<c.d<<",\"k\":"<<c.k<<",\"fp16\":"<<c.half<<",\"r\":"<<c.r<<",\"ignore\":"<<c.ign<<",\"bn\":"<<bn<<",\"offset\":"<<off<<",\"guards\":"<<guards<<",\"missing_slots\":"<<missing<<",\"cacheline_conflict\":"<<lc<<",\"px\":[";for(size_t i=0;i<c.px.size();++i)examples<<(i?",":"")<<c.px[i];examples<<"],\"py\":[";for(size_t i=0;i<c.py.size();++i)examples<<(i?",":"")<<c.py[i];examples<<"],\"x_flat\":[";for(size_t z=0;z<c.x.size();++z)examples<<(z?",":"")<<c.x[z];examples<<"],\"y_flat\":[";for(size_t z=0;z<c.y.size();++z)examples<<(z?",":"")<<c.y[z];examples<<"],\"differences\":[";int nd=0;for(size_t z=0;z<exp.size()&&nd<16;++z)if(exp[z]!=combined[z]){examples<<(nd++?",":"")<<"["<<z<<","<<exp[z]<<","<<combined[z]<<"]";}examples<<"]}\n";++saved;}}
}}
std::cout<<"{\"cases\":"<<cs.size()<<",\"runs\":"<<runs<<",\"pass\":"<<pass<<",\"fail\":"<<runs-pass<<",\"guard_fail\":"<<guard_fail<<",\"coverage_fail\":"<<coverage_fail<<",\"cacheline_conflict_runs\":"<<line_conflicts<<",\"Init_calls\":"<<init_calls<<",\"SetTiling_calls\":"<<settiling_calls<<",\"Process_calls\":"<<kernel_calls<<",\"GetBlockIdx_calls\":"<<AscendC::idx_calls<<",\"GetBlockNum_calls\":"<<AscendC::num_calls<<",\"max_offset\":"<<maxOffset<<",\"failure_topology\":{";bool first=true;for(auto&kv:bytop){std::cout<<(first?"":",")<<"\""<<kv.first<<"\":"<<kv.second;first=false;}std::cout<<"}}\n";
return 0;
}
'''
allres={}
for pkg in ['v2627-single-full','v2622-p0-dynd']:
 source=R/'ops/radius'/pkg/'op_kernel/radius.cpp';s=source.read_text(encoding='utf-8');s=s[:s.index('template <typename DT_X>\n__global__')]
 s='\n'.join(l for l in s.splitlines() if not l.startswith('#include '))
 tiling=(source.parent/'radius_tiling.h').read_text(encoding='utf-8');tiling='\n'.join(l for l in tiling.splitlines() if not l.startswith('#include ') and l!='#pragma once')
 tu=O/(pkg+'.cpp');exe=O/(pkg+'.exe');tu.write_bytes((PRE+tiling+'\n'+s+'\n'+HARNESS).encode('utf-8'))
 before=s[s.index('template <class DT_X>\nclass KernelRadius'):]
 full=source.read_text(encoding='utf-8'); original=full[full.index('template <class DT_X>\nclass KernelRadius'):full.index('template <typename DT_X>\n__global__')]
 assert before.strip()==original.strip(), 'Actual Init/SetTiling/Process not retained verbatim'
 cmd=[r'C:\mingw64\bin\g++.exe','-std=c++17','-O2','-ffp-contract=off','-w',str(tu),'-o',str(exe)]
 subprocess.run(cmd,check=True)
 res=subprocess.run([str(exe),str(O/(pkg+'_examples.jsonl'))],check=True,capture_output=True,text=True,encoding='utf-8')
 parsed=json.loads(res.stdout);parsed.update({'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'entry_functions_verbatim':True,'compile_command':cmd})
 allres[pkg]=parsed;print(pkg,json.dumps(parsed,ensure_ascii=False),flush=True)
 (O/'results.json').write_text(json.dumps(allres,ensure_ascii=False,indent=2),encoding='utf-8')
assert allres['v2627-single-full']['fail']==0, 'Actual entry gate found failure'
print('RESULT: PASS actual candidate entry; baseline differences recorded')
