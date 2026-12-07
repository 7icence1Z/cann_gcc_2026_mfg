from pathlib import Path
import subprocess
p=Path('ops/radius/v2613-hidden-bundle/op_kernel/radius.cpp')
s=p.read_text(encoding='utf-8');core=s.split('// ======== [CORE-BEGIN] ========')[1].split('// ======== [CORE-END] ========')[0]
test=r'''
int main() {
 int64_t px[]={0,1,1}, py[]={0,1,2,3};
 float x[]={0,0, 20,20}, y[]={0,0, 0,0, 0,0}; int64_t out[24];
 RadiusCoreArgs a{};a.n=2;a.m=3;a.k=4;a.bx=2;a.by=3;a.d=2;a.r=1;a.r2=1;a.seg=true;a.probe=true;a.bhead=true;
 a.x=(uint8_t*)x;a.y=(uint8_t*)y;a.px=px;a.py=py;a.o0=out;a.o1=out+12;a.q0=1;a.q1=3;
 for(auto &v:out)v=77;RadiusRunRange<2,false>(a);
 for(int i=4;i<12;i++){assert(out[i]==-1);assert(out[12+i]==-1);}
 a.seg=false;a.q0=0;a.q1=1;a.probe=false;a.bhead=false;RadiusRunRange<2,false>(a);assert(out[0]==0&&out[12]==0);
 for(int d: {1,4,8}) {
  float xx[16]={},yy[8]={};xx[d]=2;xx[d-1]=0.5f;
  a.d=d;a.n=2;a.x=(uint8_t*)xx;a.y=(uint8_t*)yy;
  RadiusRunRange<0,false>(a);assert(out[0]==0&&out[12]==0);assert(out[1]==-1&&out[13]==-1);
  uint16_t hx[16]={},hy[8]={};hx[d]=0x4000;hx[d-1]=0x3800;a.x=(uint8_t*)hx;a.y=(uint8_t*)hy;
  RadiusRunRange<0,true>(a);assert(out[0]==0&&out[12]==0);assert(out[1]==-1&&out[13]==-1);
 }
 puts("PASS empty/missing x batch; single-batch unaffected; dynamic D=1,4,8 fp32/fp16");
}
'''
base=Path('build/v2613_hidden_checks');base.mkdir(exist_ok=True)
cpp=base/'test.cpp';exe=base/'test.exe';cpp.write_bytes(('#include <cstdint>\n#include <cassert>\n#include <cstdio>\n#include <initializer_list>\n#define __aicore__\n#define __gm__\n'+core+test).encode())
subprocess.run(['g++','-O2','-std=c++17',str(cpp),'-o',str(exe)],check=True)
subprocess.run([str(exe.resolve())],check=True)
