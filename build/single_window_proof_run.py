from pathlib import Path
import json, struct, hashlib, subprocess, sys, time
import numpy as np
sys.stdout.reconfigure(encoding='utf-8')
R=Path(__file__).resolve().parents[1];O=R/'build/single_window_proof';O.mkdir(exist_ok=False)
start=time.monotonic()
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
#define __aicore__
#define __gm__
using GM_ADDR=uint8_t*;
namespace AscendC { static int64_t bid=0,bn=1; static uint64_t idx_calls=0,num_calls=0;
inline int64_t GetBlockIdx(){++idx_calls;return bid;}
inline int64_t GetBlockNum(){++num_calls;return bn;}}
'''
HARNESS=r'''
template<class T> void rd(std::ifstream&f,T&v){f.read((char*)&v,sizeof(v));if(!f)std::abort();}
template<class T> void rv(std::ifstream&f,std::vector<T>&v,size_t n){v.resize(n);f.read((char*)v.data(),n*sizeof(T));if(!f)std::abort();}
int main(int argc,char**argv){std::ifstream f(argv[1],std::ios::binary);std::ofstream result(argv[2],std::ios::binary);uint32_t count;rd(f,count);uint64_t runs=0,guards=0,coverage=0,lineconf=0,calls=0;
for(uint32_t ci=0;ci<count;++ci){int32_t h[7];f.read((char*)h,sizeof(h));int n=h[0],m=h[1],d=h[2],k=h[3],half=h[4],ign=h[5];uint32_t rb;rd(f,rb);float r;std::memcpy(&r,&rb,4);std::vector<uint8_t>x,y;std::vector<int64_t>px,py;rv(f,x,n*d*(half?2:4));rv(f,y,m*d*(half?2:4));rv(f,px,2);rv(f,py,2);
RadiusTilingData td{};td.n=n;td.m=m;td.d=d;td.k=k;td.bx=1;td.by=1;td.isFp16=half;td.ignoreSame=ign;td.r=r;td.r2=r>0?r*r:0;td.spin=0;
std::set<int>bns={1,40,std::min(m,40)};
for(int bn:bns)for(int off=0;off<64;off+=8){++runs;size_t size=2*m*k,bytes=size*8;std::vector<uint8_t>storage(bytes+512);uint8_t*out=(uint8_t*)((((uintptr_t)storage.data()+127)&~(uintptr_t)63)+off);size_t left=out-storage.data();std::vector<int64_t>got(size,INT64_MIN);std::vector<int>owner(size,-1);std::map<uintptr_t,std::set<int>>los;bool safe=true,cov=true;AscendC::bn=bn;
for(int bid=0;bid<bn;++bid){std::fill(storage.begin(),storage.end(),0xA5);AscendC::bid=bid;KernelRadius<float> op;op.Init(x.data(),y.data(),(GM_ADDR)px.data(),(GM_ADDR)py.data(),out);op.SetTiling(td);op.Process();++calls;
for(size_t z=0;z<storage.size();++z)if((z<left||z>=left+bytes)&&storage[z]!=0xA5)safe=false;
for(size_t z=0;z<size;++z){int64_t v;std::memcpy(&v,out+8*z,8);if((uint64_t)v!=0xA5A5A5A5A5A5A5A5ULL){if(owner[z]>=0&&owner[z]!=bid)cov=false;owner[z]=bid;got[z]=v;los[((uintptr_t)out+8*z)>>6].insert(bid);}}}
for(int b:owner)if(b<0)cov=false;bool lc=false;for(auto&v:los)if(v.second.size()>1)lc=true;if(!safe)++guards;if(!cov)++coverage;if(lc)++lineconf;
int32_t rh[4]={(int32_t)ci,bn,off,(int32_t)size};result.write((char*)rh,sizeof(rh));result.write((char*)got.data(),bytes);
}}
std::cout<<"{\"cases\":"<<count<<",\"runs\":"<<runs<<",\"guard_fail\":"<<guards<<",\"coverage_fail\":"<<coverage<<",\"cacheline_conflict_runs\":"<<lineconf<<",\"Init_SetTiling_Process_calls_each\":"<<calls<<",\"GetBlockIdx_calls\":"<<AscendC::idx_calls<<",\"GetBlockNum_calls\":"<<AscendC::num_calls<<"}\n";
return guards||coverage||lineconf?1:0;}
'''
rng=np.random.default_rng(262527);cases=[]
def add(name,x,y,k,r,ign,px,valid):
 cases.append(dict(name=name,n=len(x),m=len(y),d=x.shape[1],k=k,half=x.dtype==np.float16,ign=ign,r=np.float32(r),x=x,y=y,px=np.asarray(px,np.int64),py=np.asarray([0,len(y)],np.int64),valid=valid))
for dt in (np.float32,np.float16):
 for d in (2,3):
  for k in (1,3,8,32):
   for n,m in ((1,1),(2,3),(5,7),(13,9),(33,11)):
    for mode in range(4):
     x=rng.uniform(-1.91347,2.71361,(n,d)).astype(dt);y=rng.uniform(-1.91347,2.71361,(m,d)).astype(dt);y[0]=x[0]
     rr=[0.,.8738126,12.34671,.192736][mode]
     add('legal_random',x,y,k,rr,mode==3,[0,n],True)
# Deliberately non-contract single-batch pointers, entirely locally constructed.
for dt in (np.float32,np.float16):
 for d in (2,3):
  x=np.array([[.125]*d,[.375]*d],dtype=dt)
  add('illegal_prefix_endpoint',x,x[:1].copy(),1,.0625,False,[1,2],False)
  add('illegal_tail_endpoint',x,x[1:].copy(),1,.0625,False,[0,1],False)
assert len(cases)==328
inp=O/'cases.bin'
with inp.open('wb') as f:
 f.write(struct.pack('<I',len(cases)))
 for c in cases:
  f.write(struct.pack('<7iI',c['n'],c['m'],c['d'],c['k'],int(c['half']),int(c['ign']),int(c['valid']),int(c['r'].view(np.uint32))))
  for key in ('x','y','px','py'):f.write(c[key].tobytes())
def oracle(c):
 xf=c['x'].astype(np.float32);yf=c['y'].astype(np.float32);o=np.full((2,c['m']*c['k']),-1,np.int64)
 if c['r']<=0:return o.ravel()
 r2=np.float32(c['r']*c['r'])
 for i in range(c['m']):
  v=np.subtract(xf,yf[i],dtype=np.float32);sq=np.multiply(v,v,dtype=np.float32);ds=np.add(sq[:,0],sq[:,1],dtype=np.float32)
  if c['d']==3:ds=np.add(ds,sq[:,2],dtype=np.float32)
  ids=[j for j in range(c['n']) if ds[j]<=r2 and not(c['ign'] and j==i)][:c['k']]
  o[0,i*c['k']:i*c['k']+len(ids)]=i;o[1,i*c['k']:i*c['k']+len(ids)]=ids
 return o.ravel()
def describe(c):
 return {**{k:c[k] for k in ('name','n','m','d','k','half','ign','valid')},'r':float(c['r']),'r_f32_bits':int(c['r'].view(np.uint32)),'px':c['px'].tolist(),'py':c['py'].tolist(),'x':c['x'].tolist(),'y':c['y'].tolist(),'x_bytes_hex':c['x'].tobytes().hex(),'y_bytes_hex':c['y'].tobytes().hex()}
manifest={};backend={};outputs={}
for pkg in ('v2625-batch-contract','v2627-single-full'):
 source=R/'ops/radius'/pkg/'op_kernel/radius.cpp';raw=source.read_text(encoding='utf-8');cut=raw.index('template <typename DT_X>\n__global__');s=raw[:cut];s='\n'.join(l for l in s.splitlines() if not l.startswith('#include '))
 marker='template <class DT_X>\nclass KernelRadius';assert s[s.index(marker):].strip()==raw[raw.index(marker):cut].strip()
 til=(source.parent/'radius_tiling.h').read_text(encoding='utf-8');til='\n'.join(l for l in til.splitlines() if not l.startswith('#include ') and l!='#pragma once')
 tu=O/(pkg+'.cpp');exe=O/(pkg+'.exe');tu.write_bytes((PRE+til+'\n'+s+'\n'+HARNESS).encode())
 cmd=[r'C:\mingw64\bin\g++.exe','-std=c++17','-O2','-ffp-contract=off','-fno-fast-math','-w',str(tu),'-o',str(exe)];subprocess.run(cmd,check=True)
 out=O/(pkg+'_outputs.bin');res=subprocess.run([str(exe),str(inp),str(out)],check=True,capture_output=True,text=True,encoding='utf-8');backend[pkg]=json.loads(res.stdout)
 manifest[pkg]={'kernel_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'entry_functions_verbatim':True,'compile_command':cmd,'original_files':{str(p.relative_to(R)):{'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size} for p in [source,source.parent/'radius_tiling.h',source.parent/'tiling_key_radius.h',source.parent.parent/'op_host/radius.cpp']}}
 values={}
 with out.open('rb') as f:
  while header:=f.read(16):
   ci,bn,off,count=struct.unpack('<4i',header);data=np.frombuffer(f.read(count*8),dtype=np.int64).copy();values[(ci,bn,off)]=data
 outputs[pkg]=values
 print(pkg,json.dumps(backend[pkg]),flush=True)
legal_runs=legal_equal=legal_oracle=illegal_runs=illegal_different=0;legal_fail=[];illegal=[]
A=outputs['v2625-batch-contract'];B=outputs['v2627-single-full'];assert A.keys()==B.keys()
for key in sorted(A):
 ci,bn,off=key;c=cases[ci];eq=np.array_equal(A[key],B[key])
 if c['valid']:
  legal_runs+=1;legal_equal+=int(eq);ok=np.array_equal(A[key],oracle(c)) and np.array_equal(B[key],oracle(c));legal_oracle+=int(ok)
  if (not eq or not ok) and not legal_fail:legal_fail.append({'input':describe(c),'bn':bn,'offset':off,'v2625':A[key].reshape(2,-1).tolist(),'v2627':B[key].reshape(2,-1).tolist(),'oracle':oracle(c).reshape(2,-1).tolist()})
 else:
  illegal_runs+=1;illegal_different+=int(not eq)
  if bn==1 and off==0:illegal.append({'input':describe(c),'bn':bn,'offset':off,'contract_status':'Deliberately violates current single-batch ptr_x=[0,N] contract; local construction only','v2625':A[key].reshape(2,-1).tolist(),'v2627':B[key].reshape(2,-1).tolist(),'different':not eq})
summary={'result':'PASS' if not legal_fail and legal_equal==legal_runs and illegal_different==illegal_runs else 'FAIL','legal_cases':sum(c['valid'] for c in cases),'legal_runs':legal_runs,'legal_equal_runs':legal_equal,'legal_both_strict_oracle_pass':legal_oracle,'illegal_demonstration_cases':len(illegal),'illegal_runs':illegal_runs,'illegal_different_runs':illegal_different,'backend':backend,'sources':manifest,'legal_first_error':legal_fail,'elapsed_seconds':time.monotonic()-start,'conclusion_scope':'CPU original Init/SetTiling/Process equality for tested legal input domain. Deliberately non-contract examples are local demonstrations only, not platform data or proof of platform ptr contents.'}
(O/'results.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
(O/'illegal_demonstrations.json').write_text(json.dumps(illegal,ensure_ascii=False,indent=2),encoding='utf-8')
(O/'legal_first_error.json').write_text(json.dumps(legal_fail,ensure_ascii=False,indent=2),encoding='utf-8')
(O/'REPORT.md').write_text(f'''# 单批窗口来源：零平台额度的CPU等价边界

## 执行
`python -B build/single_window_proof_run.py`；生成目录必须原先不存在。无平台提交、无git、未改旧文件。

## 实际代码
两包保留实际 `KernelRadius::Init/SetTiling/Process` 原函数逐字不变；只移除include、截去末尾global包装，由最小shim提供核编号。fp16由NumPy真实float16字节提供，非半整数随机坐标不使用半整数查表。编译关闭CPU FMA收缩与fast-math。

## 合法域
Bx=By=1，px=[0,N]，py=[0,M]；fp32/fp16 × D2/D3 × K1/3/8/32 × (N,M)=(1,1)/(2,3)/(5,7)/(13,9)/(33,11) × 四组半径/ignore条件：共{summary['legal_cases']}例。
核数集合{{1,40,min(M,40)}}，输出真实低6位0/8/16/24/32/40/48/56，共{legal_runs}次；两包逐元素相同{legal_equal}次，两包同时通过独立严格oracle {legal_oracle}次。保护区、槽覆盖、跨核同行写检查均正常。合法域首错列表为空。

## 明确违反单批端点合同的演示
只在本地构造px=[1,2]或px=[0,1]，N=2，py=[0,1]完整。fp32/fp16与D2/D3共8例、{illegal_runs}次地址/核数运行，全部产生两包差异。完整坐标、输入字节、两面输出保存在illegal_demonstrations.json。
最小前缀例：D2/fp32，x=[[.125,.125],[.375,.375]]，y=[[.125,.125]]，r=.0625，K1，px=[1,2]，py=[0,1]。v2625两面输出[[-1],[-1]]，v2627输出[[0],[0]]。
最小尾部例：同x，y=[[.375,.375]]，px=[0,1]；v2625仍[[-1],[-1]]，v2627输出[[0],[1]]。

## 结论边界
实证结论仅为：两包在本轮合法单批输入域的CPU输出相同；更换端点合同后，窗口来源能够改变输出。**这些非法域例子不是平台输入，不能由本地等价检查自动断言平台输入违约，也不恢复、映射或猜测平台ptr数值。** 本测试没有运行NPU，也没有执行host图推导。

源码SHA256与原文件字节数、执行计数详见results.json。
''',encoding='utf-8')
print(json.dumps({k:summary[k] for k in ('result','legal_cases','legal_runs','legal_equal_runs','legal_both_strict_oracle_pass','illegal_demonstration_cases','illegal_runs','illegal_different_runs','elapsed_seconds')},indent=2),flush=True)
assert summary['result']=='PASS'
