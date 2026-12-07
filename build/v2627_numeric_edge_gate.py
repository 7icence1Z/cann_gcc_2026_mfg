from pathlib import Path
import struct, json, hashlib, subprocess, warnings, collections, time, sys
import numpy as np
sys.stdout.reconfigure(encoding='utf-8')
R=Path(__file__).resolve().parents[1]; O=R/'build/v2627_numeric_edge'; O.mkdir(exist_ok=False)
start=time.monotonic(); warning_counts=collections.Counter()
PRE=r'''
#include <cstdint>
#include <cstring>
#include <cstdlib>
#include <vector>
#include <string>
#include <iostream>
#include <fstream>
#include <algorithm>
#include <map>
#include <set>
#define __aicore__
#define __gm__
using GM_ADDR=uint8_t*;
namespace AscendC { static int64_t bid=0,bn=1; static uint64_t idx_calls=0,num_calls=0;
inline int64_t GetBlockIdx(){++idx_calls;return bid;}
inline int64_t GetBlockNum(){++num_calls;return bn;}
}
'''
HARNESS=r'''
template<class T> void rd(std::ifstream&f,T&v){f.read(reinterpret_cast<char*>(&v),sizeof(v));if(!f)std::abort();}
template<class T> void rv(std::ifstream&f,std::vector<T>&v,size_t n){v.resize(n);f.read(reinterpret_cast<char*>(v.data()),n*sizeof(T));if(!f)std::abort();}
int main(int argc,char**argv){std::ifstream f(argv[1],std::ios::binary);uint32_t count;rd(f,count);uint64_t runs=0,pass=0,fail=0,guardfail=0,coveragefail=0,linefail=0,calls=0,r2bad=0;int saved=0;
std::ofstream errs(argv[2]);
for(uint32_t ci=0;ci<count;++ci){int32_t h[8];f.read((char*)h,sizeof(h));int n=h[0],m=h[1],d=h[2],k=h[3],half=h[4],ign=h[5],bx=h[6],by=h[7];uint32_t rbits,r2bits;rd(f,rbits);rd(f,r2bits);float radius;std::memcpy(&radius,&rbits,4);std::vector<uint8_t>x,y;std::vector<int64_t>px,py,exp;rv(f,x,n*d*(half?2:4));rv(f,y,m*d*(half?2:4));rv(f,px,bx+1);rv(f,py,by+1);rv(f,exp,2*m*k);
RadiusTilingData td{};td.n=n;td.m=m;td.d=d;td.k=k;td.bx=bx;td.by=by;td.isFp16=half;td.ignoreSame=ign;td.r=radius;td.r2=(radius>0.0f)?radius*radius:0.0f;td.spin=0;uint32_t actualr2;std::memcpy(&actualr2,&td.r2,4);if(actualr2!=r2bits)++r2bad;
for(int bn:{1,40})for(int off:{0,8,56}){++runs;size_t bytes=exp.size()*8;std::vector<uint8_t>storage(bytes+512);uintptr_t aligned=((uintptr_t)storage.data()+127)&~(uintptr_t)63;uint8_t*out=(uint8_t*)aligned+off;size_t left=out-storage.data();std::vector<int64_t>got(exp.size(),INT64_MIN);std::vector<int>owners(exp.size(),-1);std::map<uintptr_t,std::set<int>>los;bool guard=true,cov=true;
AscendC::bn=bn;
for(int bid=0;bid<bn;++bid){std::fill(storage.begin(),storage.end(),0xA5);AscendC::bid=bid;KernelRadius<float> op;op.Init(x.data(),y.data(),(GM_ADDR)px.data(),(GM_ADDR)py.data(),out);op.SetTiling(td);op.Process();++calls;
for(size_t z=0;z<storage.size();++z)if((z<left||z>=left+bytes)&&storage[z]!=0xA5)guard=false;
for(size_t z=0;z<exp.size();++z){int64_t v;std::memcpy(&v,out+8*z,8);if((uint64_t)v!=0xA5A5A5A5A5A5A5A5ULL){if(owners[z]>=0&&owners[z]!=bid)cov=false;owners[z]=bid;got[z]=v;los[((uintptr_t)out+8*z)>>6].insert(bid);}}}
for(int own:owners)if(own<0)cov=false;bool lineok=true;for(auto&v:los)if(v.second.size()>1)lineok=false;
if(!guard)++guardfail;if(!cov)++coveragefail;if(!lineok)++linefail;
bool same=got==exp;if(same&&guard&&cov&&lineok)++pass;else{++fail;if(saved<32){size_t first=0;while(first<exp.size()&&got[first]==exp[first])++first;errs<<"{\"case\":"<<ci<<",\"bn\":"<<bn<<",\"offset\":"<<off<<",\"guard\":"<<guard<<",\"coverage\":"<<cov<<",\"line_ok\":"<<lineok<<",\"first_element\":"<<first;if(first<exp.size())errs<<",\"expected\":"<<exp[first]<<",\"actual\":"<<got[first];errs<<"}\n";++saved;}}}}
std::cout<<"{\"cases\":"<<count<<",\"runs\":"<<runs<<",\"pass\":"<<pass<<",\"fail\":"<<fail<<",\"guard_fail\":"<<guardfail<<",\"coverage_fail\":"<<coveragefail<<",\"cacheline_fail\":"<<linefail<<",\"host_r2_bit_mismatches\":"<<r2bad<<",\"Init_SetTiling_Process_calls_each\":"<<calls<<",\"GetBlockIdx_calls\":"<<AscendC::idx_calls<<",\"GetBlockNum_calls\":"<<AscendC::num_calls<<"}\n";return fail||r2bad?1:0;}
'''
source=R/'ops/radius/v2627-single-full/op_kernel/radius.cpp';raw=source.read_text(encoding='utf-8');cut=raw.index('template <typename DT_X>\n__global__');s=raw[:cut];s='\n'.join(l for l in s.splitlines() if not l.startswith('#include '))
mark='template <class DT_X>\nclass KernelRadius';assert s[s.index(mark):].strip()==raw[raw.index(mark):cut].strip()
til=source.parent/'radius_tiling.h';t=til.read_text(encoding='utf-8');t='\n'.join(l for l in t.splitlines() if not l.startswith('#include ') and l!='#pragma once')
tu=O/'actual_entry.cpp';exe=O/'actual_entry.exe';tu.write_bytes((PRE+t+'\n'+s+'\n'+HARNESS).encode())
cmd=[r'C:\mingw64\bin\g++.exe','-O2','-std=c++17','-ffp-contract=off','-fno-fast-math','-w',str(tu),'-o',str(exe)];subprocess.run(cmd,check=True)
rng=np.random.default_rng(2627001);cases=[];families=['radius_nextafter','positive_r2_underflow','r_zero','float32_overflow','signed_zero','fp16_extrema','noninteger_random'];warn_cases=[]
def bits(v):return int(np.asarray(v,dtype=np.float32).view(np.uint32))
def fhex(a):return np.asarray(a).tobytes().hex()
def oracle(x,y,px,py,k,r,ign):
 # Inputs already rounded to their actual storage dtype. All arithmetic here is explicitly f32.
 xf=x.astype(np.float32);yf=y.astype(np.float32);rh=np.float32(r);r2=np.multiply(rh,rh,dtype=np.float32) if rh>np.float32(0) else np.float32(0)
 out=np.full((2,len(y)*k),-1,np.int64)
 for i in range(len(y)):
  b=int(np.searchsorted(py,i,side='right')-1)
  if rh<=0 or b>=len(px)-1:continue
  diff=np.subtract(xf,yf[i],dtype=np.float32);sq=np.multiply(diff,diff,dtype=np.float32)
  ds=np.add(sq[:,0],sq[:,1],dtype=np.float32)
  if x.shape[1]==3:ds=np.add(ds,sq[:,2],dtype=np.float32)
  ids=[j for j in range(int(px[b]),int(px[b+1])) if ds[j]<=r2 and not(ign and j==i)][:k]
  out[0,i*k:i*k+len(ids)]=i;out[1,i*k:i*k+len(ids)]=ids
 return rh,r2,out
with warnings.catch_warnings(record=True) as allwarn:
 warnings.simplefilter('always',RuntimeWarning)
 with np.errstate(over='warn',under='warn',invalid='warn',divide='warn'):
  for dt in [np.float32,np.float16]:
   for d in [2,3]:
    for k in [1,3,17]:
     for family in families:
      for topology in ['single','multi_empty']:
       for rep in range(6):
        n,m=[(1,1),(2,3),(5,7),(13,9),(7,5),(9,4)][rep];x=rng.uniform(-1.71,2.93,(n,d));y=rng.uniform(-1.71,2.93,(m,d));r=1.00000003
        if family=='radius_nextafter':
         r=[1.0,0.1000000003,0.7071067811865476,1e-20,2.99999997,65504.0][rep];rh=np.float32(r); axis=[np.nextafter(rh,np.float32(0)),rh,np.nextafter(rh,np.float32(np.inf))];x=np.zeros((n,d));y=np.zeros((m,d));
         for j in range(n):x[j,0]=axis[j%3]
        elif family=='positive_r2_underflow':
         r=[float(np.nextafter(np.float32(0),np.float32(1))),1e-30,1e-23,2e-23,1e-22,1e-21][rep];x=rng.uniform(-2,2,(n,d))*r;y=rng.uniform(-2,2,(m,d))*r;x[0]=0;y[0]=0
        elif family=='r_zero':r=0.0;x[0]=y[0]
        elif family=='float32_overflow':
         mx=float(np.finfo(dt).max); x=np.zeros((n,d));y=np.zeros((m,d));r=[1.,1e20,float(np.finfo(np.float32).max),1e-20,1e10,1e30][rep]
         for j in range(n):x[j]=mx if j%2==0 else -mx
         for i in range(m):y[i]=-mx if i%2==0 else mx
        elif family=='signed_zero':
         r=[0.,float(np.nextafter(np.float32(0),np.float32(1))),1e-22,1e-10,0.1,1.][rep];x=np.zeros((n,d));y=np.zeros((m,d));x[::2]=-0.;y[1::2]=-0.
        elif family=='fp16_extrema':
         vals=np.array([0.,-0.,2**-24,-2**-24,2**-14,-2**-14,65504.,-65504.],np.float32);x=np.resize(vals,(n,d));y=np.resize(vals[::-1],(m,d));r=[2**-24,2**-14,1.,65504.,131008.,1e-22][rep]
        else:
         scale=[1e-12,0.01371,3.14159,127.003,1e4,1e-4][rep];x*=scale;y*=scale;r=abs(rng.normal())*scale;x[0]=y[0]
        x=np.asarray(x,dtype=dt);y=np.asarray(y,dtype=dt);assert np.isfinite(x).all() and np.isfinite(y).all()
        bx=1 if topology=='single' else 3;by=bx;px=np.linspace(0,n,bx+1,dtype=np.int64);py=np.linspace(0,m,by+1,dtype=np.int64)
        if bx==3:px[1]=px[2]
        ign=bool(rep%2);w0=len(allwarn);rh,r2,out=oracle(x,y,px,py,k,r,ign)
        if len(allwarn)>w0:warn_cases.append(len(cases))
        cases.append({'family':family,'rep':rep,'dtype':np.dtype(dt).name,'d':d,'k':k,'n':n,'m':m,'px':px,'py':py,'ignore':ign,'radius_python':r,'r':rh,'r2':r2,'x':x,'y':y,'out':out})
 for w in allwarn:warning_counts[str(w.message)]+=1
assert len(cases)==1008
inp=O/'cases.bin'
with inp.open('wb') as f:
 f.write(struct.pack('<I',len(cases)))
 for c in cases:
  f.write(struct.pack('<8i2I',c['n'],c['m'],c['d'],c['k'],int(c['dtype']=='float16'),int(c['ignore']),len(c['px'])-1,len(c['py'])-1,bits(c['r']),bits(c['r2'])))
  for key in ['x','y','px','py','out']:f.write(c[key].tobytes())
err=O/'first_errors.jsonl';p=subprocess.run([str(exe),str(inp),str(err)],capture_output=True,text=True,encoding='utf-8');print(p.stdout,flush=True)
parsed=json.loads(p.stdout)
first=[]
for line in err.read_text().splitlines():
 e=json.loads(line);c=cases[e['case']];e['input']={key:c[key] for key in ['family','rep','dtype','d','k','n','m','ignore','radius_python']};e['input'].update({'r_f32_bits':bits(c['r']),'r2_f32_bits':bits(c['r2']),'x_hex':fhex(c['x']),'y_hex':fhex(c['y']),'px':c['px'].tolist(),'py':c['py'].tolist(),'expected':c['out'].tolist()});first.append(e)
(O/'errors.json').write_text(json.dumps(first,ensure_ascii=False,indent=2),encoding='utf-8')
summary={'result':'PASS' if parsed['fail']==0 and parsed['host_r2_bit_mismatches']==0 else 'FAIL','kind':'CPU actual Init/SetTiling/Process; not NPU','source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'entry_functions_verbatim':True,'compile_command':cmd,'oracle':'NumPy float32 subtract, multiply, D2 add then D3 add; actual f16 bytes astype(f32); host radius rounds to f32 before squared f32','families':dict(collections.Counter(c['family'] for c in cases)),'numpy_warning_policy':'np.errstate(over/under/invalid/divide=warn), warnings.catch_warnings(record=True); expected warnings counted, not treated as mismatches; no input NaN/Inf','numpy_warning_counts':dict(warning_counts),'oracle_cases_with_warning':len(warn_cases),'backend':parsed,'returncode':p.returncode,'elapsed_seconds':time.monotonic()-start,'first_errors':first[:1]}
(O/'results.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(summary,ensure_ascii=False,indent=2));assert summary['result']=='PASS';assert p.returncode==0
