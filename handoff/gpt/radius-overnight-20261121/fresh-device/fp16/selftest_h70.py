"""CPU mock compile+runtime only; not a CANN ABI or timing test."""
from pathlib import Path
import os
import subprocess as sp
import sys
import tempfile
from harden_h70 import transform
from seam_fixture import gen
MOCK=r"""
#pragma once
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <cstdio>
using aclDataType=int; using aclrtStream=void*; using aclrtEvent=void*;
struct aclTensor{void *p;}; struct aclOpExecutor{aclTensor *out;};
enum {ACL_FLOAT16,ACL_FLOAT,ACL_INT64,ACL_FORMAT_ND,ACL_MEM_MALLOC_HUGE_FIRST,ACL_MEMCPY_HOST_TO_DEVICE,ACL_MEMCPY_DEVICE_TO_HOST};
bool fault(const char*s){auto p=getenv("FAULT");return p&&strcmp(p,s)==0;}
int aclInit(const char*){return 0;} int aclrtSetDevice(int){return 0;}
int aclrtCreateStream(void**p){*p=(void*)1;return 0;}
int aclrtMalloc(void**p,size_t n,int){*p=malloc(n);return *p?0:1;}
int aclrtMemcpy(void*d,size_t cap,const void*s,size_t n,int){if(n>cap)return 1;memcpy(d,s,n);return 0;}
aclTensor* aclCreateTensor(int64_t*,int,aclDataType,int64_t*,int,int,int64_t*,int,void*p){return new aclTensor{p};}
int aclnnRadiusGetWorkspaceSize(aclTensor*,aclTensor*,aclTensor*,aclTensor*,double,int64_t,bool,aclTensor*o,uint64_t*w,aclOpExecutor**e){*w=0;*e=new aclOpExecutor{o};return 0;}
int aclSetAclOpExecutorRepeatable(aclOpExecutor*){return 0;}
int aclnnRadius(void*,uint64_t,aclOpExecutor*e,void*){
    static int calls=0; ++calls;
    if(calls==2&&fault("warm"))return 17;
    if(calls==6&&fault("stale"))return 0;
    auto *f=fopen(getenv("REFERENCE"),"rb"); if(!f)return 7;
    auto n=fread(e->out->p,1,(calls==6&&fault("half"))?122880:245760,f);
    fclose(f);return n?0:7;
}
int aclrtSynchronizeStream(void*){return 0;}
int aclrtCreateEvent(void**p){*p=(void*)1;return 0;}
int aclrtRecordEvent(void*,void*){return fault("event")?8:0;}
int aclrtSynchronizeEvent(void*){return 0;}
int aclrtEventElapsedTime(float*p,void*,void*){*p=fault("zero")?0:0.008f;return 0;}
void aclrtDestroyEvent(void*){} void aclDestroyTensor(aclTensor*p){delete p;} void aclrtFree(void*p){free(p);}
void aclrtDestroyStream(void*){} void aclrtResetDevice(int){} void aclFinalize(){}
"""
with tempfile.TemporaryDirectory() as d:
    p=Path(d)
    (p/'acl').mkdir();(p/'aclnn').mkdir()
    (p/'acl/acl.h').write_text(MOCK)
    for f in ['aclnn/acl_meta.h','aclnn_radius.h']:(p/f).touch()
    for name,data in gen().items():(p/name).write_bytes(data)
    s=transform(Path(sys.argv[1]).read_text())
    (p/'driver.cpp').write_text(s)
    sp.run(['g++','-std=c++17','-O2','-I',d,str(p/'driver.cpp'),'-ldl','-o',str(p/'driver')],check=True)
    def run(fault,success,n=2,dtype='fp16'):
        v=sp.run(['./driver','240','64','5800','2','0.25',str(n),d,dtype],
                 cwd=d,env=dict(os.environ,FAULT=fault,REFERENCE=str(p/'ref.bin')),capture_output=True,text=True)
        assert (v.returncode==0)==success,(fault,v.stdout,v.stderr)
        assert v.stdout.count('stream_event_us=')==(n if success else 0),(fault,v.stdout)
        if success:assert (p/'verified_out.bin').read_bytes()==(p/'ref.bin').read_bytes()
        print('PASS',fault or 'nominal',n)
    run('',True);run('',True,0)
    for f in ['warm','stale','half','event','zero']:
        run(f,False)
    run('wrong-dtype',False,dtype='f16')
    (p/'ref.bin').write_bytes(b'')
    run('empty-ref',False)
print('PASS C++ CPU mock; no CANN/NPU run')
