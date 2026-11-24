"""On the cloud host: python3 contract_cases.py PACKAGE [PACKAGE ...]. Uses driver24."""
from pathlib import Path
import os
import re
import subprocess
import sys
import numpy as np

def fixture(case):
    # Repeated coordinates in every batch expose cross-batch leakage, even with an empty middle batch.
    tag, n, m, k, d, dtype, r, ign, px, py = case
    rng=np.random.RandomState(347)
    t=np.float16 if dtype=='fp16' else np.float32
    x=rng.uniform(-4,4,(n,d)).astype(t)
    y=rng.uniform(-4,4,(m,d)).astype(t)
    for l,h in zip(px,px[1:]):
        if h-l>=5:
            x[l:l+5]=0
            x[l,0]=r
            x[l+1,0]=r/2
    if tag=="minimal_two":
        x[:]=0
        y[:]=0
    if tag=='pages_skew':
        x[256:6447]=0
        x[256:6447,0]=np.linspace(r,0,6191,dtype=t)
    y[::7]=0
    y[:min(n,m):13]=x[:min(n,m):13]
    if tag=="firstk_tiles":
        x[:]=9
        y[:]=0
        for start,stop in zip(px,px[1:]):
            for j in (start,start+1,start+2047,start+2048,start+2049,stop-3,stop-2,stop-1):
                x[j]=0
                x[j,0]=r if j<start+2048 else r/2
    ref=np.full((2,m,k),-1,'i8')
    for b,(l,h) in enumerate(zip(py,py[1:])):
        if b+1>=len(px) or r==0: continue
        pts=x[px[b]:px[b+1]].astype('f4')
        for i in range(l,h):
            v=(pts-y[i].astype('f4'))**2
            z=v[:,0]+v[:,1]
            if d==3: z=z+v[:,2]
            ids=np.flatnonzero(z<=np.float32(r)**np.float32(2))+px[b]
            if ign: ids=ids[ids!=i]
            ids=ids[:k]
            ref[0,i,:len(ids)]=i
            ref[1,i,:len(ids)]=ids
    p=Path('/root/rb/bins')/('contract24_'+tag)
    p.mkdir(exist_ok=True)
    for key,arr in [('x',x),('y',y),('ptrx',np.array(px,'i8')),('ptry',np.array(py,'i8')),('ref',ref)]:
        arr.tofile(p/(key+'.bin'))
    return p

def cases():
    yield ('overlap',448,20,8,2,'fp32',1,0,[0,224,448],[0,8,20])
    yield ('missing',448,20,8,2,'fp16',1,1,[0,448],[0,8,20])
    yield ('empty',257,36,5,3,'fp16',.5,1,[0,130,130,257],[0,8,16,36])
    yield ('zero',257,36,5,3,'fp16',0,0,[0,130,130,257],[0,8,16,36])
    yield ('edge',16385,1152,64,2,'fp16',.125,1,[0,16385],[0,1152])
    yield ('dense3',57599,1024,64,3,'fp16',2,1,[0,57599],[0,1024])
    yield ('edge32',16383,1040,64,2,'fp32',.125,0,[0,16383],[0,1040])

if __name__=='__main__':
    import fcntl
    failed=[]
    page_cases=[
        ('pages_skew',8191,795,64,2,'fp16',.125,1,[0,8191],[0,795]),
        ('pages_top',8192,867,32,2,'fp32',.125,1,[0,8192],[0,867]),
        ('pages_above',8193,967,32,2,'fp32',.125,0,[0,8193],[0,967]),
        ('pages_min',513,687,8,2,'fp16',.125,0,[0,513],[0,687]),
    ]
    small_cases=[
        ('minimal_two',4,2,2,2,'fp32',1,0,[0,2,4],[0,1,2]),
        ('small_3h',447,75,32,3,'fp16',.5,1,[0,447],[0,75]),
        ('small_3f',449,64,32,3,'fp32',1,0,[0,449],[0,64]),
        ('small_d2edge',2048,63,8,2,'fp32',.5,1,[0,65,65,2048],[0,19,30,63]),
        ('small_zero',511,44,32,3,'fp16',0,1,[0,511],[0,44]),
        ('small_all',511,32,128,3,'fp16',100,1,[0,511],[0,32]),
        ('small_d2tail',2047,73,128,2,'fp16',1,0,[0,2047],[0,73]),
        ('small_over',2049,63,64,2,'fp32',.5,1,[0,2049],[0,63]),
        ('firstk_tiles',8197,19,5,2,'fp16',.125,1,[0,4113,8197],[0,9,19]),
        ('small_long',12289,20,8,2,'fp32',1,1,[0,31,123,12289],[0,3,14,20]),
        ('small_one',1,3,1,2,'fp32',1,0,[0,1],[0,2,3]),
    ]
    check_small='--small' in sys.argv
    if check_small: sys.argv.remove('--small')
    check_pages='--pages' in sys.argv
    if check_pages: sys.argv.remove('--pages')
    for case in small_cases if check_small else page_cases if check_pages else cases():
        path=fixture(case)
        tag,n,m,k,d,dtype,r,ign,_,_=case
        for variant in sys.argv[1:]:
            assert re.fullmatch('v[0-9]+-[a-z0-9-]+',variant)
            env=os.environ.copy()
            ins=Path('/root/rb/inst')/variant/'install/vendors/customize'
            assert (ins/'op_api/lib/libcust_opapi.so').is_file()
            env['ASCEND_CUSTOM_OPP_PATH']=str(ins)
            env['LD_LIBRARY_PATH']=str(ins/'op_api/lib')+':'+env['LD_LIBRARY_PATH']
            args=list(map(str,('/root/rb/bin/driver25',m,k,n,d,r,3,path,dtype,ign,0)))
            with open('/root/rb/ab24-device.lock','a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                rr=subprocess.run(args,capture_output=True,text=True,env=env,timeout=45)
            print(tag,variant,rr.returncode,rr.stdout,rr.stderr,flush=True)
            if rr.returncode or f'RUN rc=0 verify=PASS mismatches=0/{2*m*k}' not in rr.stdout:
                failed.append((tag,variant))
    print('FAILED',failed)
    sys.exit(bool(failed))
