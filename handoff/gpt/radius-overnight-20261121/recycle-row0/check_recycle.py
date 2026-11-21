"""Shim checks for actual recycle arm, with true host memory phase controls."""
from pathlib import Path
import shutil
import sys
import tempfile
import numpy as np

sandbox,base,arm=map(lambda p:Path(p).resolve(),sys.argv[1:])
sys.argv[:]=sys.argv[:1]
configs=[# dtype, D, M, K, bn, phase, r, expected reused chunks
    ('f16',2,520,8,1,0,.25,2),  # cap hit + nonzero qbase
    ('f16',3,520,8,1,0,.25,2),
    ('f32',3,520,8,1,0,.25,2),
    ('f32',2,520,8,1,0,.25,0),  # NB512
    ('f32',2,120,64,4,0,.25,4),
    ('f16',2,120,64,4,0,.25,4),
    ('f16',2,120,64,4,8,.25,0), # burst disabled for misaligned base
    ('f16',2,120,64,1,0,.25,0), # cap disables burst
    ('f16',2,120,64,4,0,0.,4),  # canScan=false but writes both padding rows
]
with tempfile.TemporaryDirectory(prefix='recycle-check-') as tmp:
    t=Path(tmp); box=t/'sandbox'
    shutil.copytree(sandbox,box,ignore=shutil.ignore_patterns('_out','__pycache__'))
    p=box/'harness/drv.cpp'
    d=p.read_text(encoding='utf-8')
    old='    __gm__ int64_t *o0 = big.data() + PAD;'
    new='''    const char *p = getenv("RADIUS_TEST_PHASE");
    const uint64_t phase = p ? strtoull(p, nullptr, 10) : 0;
    const int64_t head = PAD + (int64_t)((((phase - (uintptr_t)(big.data() + PAD)) & 63u)) >> 3);
    __gm__ int64_t *o0 = big.data() + head;'''
    assert d.count(old)==1
    d=d.replace('2 * E + 2 * PAD','2 * E + 3 * PAD').replace(old,new)
    d=d.replace('2 * E + PAD + t','2 * E + head + t').replace('(PAD + t)','(head + t)')
    p.write_text(d,encoding='utf-8')
    p=box/'suite.py'
    s=p.read_text(encoding='utf-8')
    assert s.count('sys.exit(main())')==1
    ctx={'__file__':str(p)}
    exec(compile(s.replace('sys.exit(main())',''),str(p),'exec'),ctx)
    ab=ctx['ab']
    a=arm.read_text(encoding='utf-8')
    mark='if (sk.defer0) { PipeBarrier<PIPE_ALL>(); }'
    assert a.count(mark)==1
    a=a.replace(mark,'if (sk.defer0) { fprintf(stderr,"RECYCLE %lld %u\\n",(long long)qbase,wEnd); PipeBarrier<PIPE_ALL>(); }')
    probe=t/'trace.cpp'
    probe.write_text(a,encoding='utf-8')
    ex=[]
    for name,kernel in [('base',base),('probe',probe)]:
        ctx['KERNEL']=str(kernel)
        ex.append(ctx['compose'](True,name))
    import os
    for dt,D,M,K,bn,phase,r,expect in configs:
        N=4112
        g=np.random.default_rng(501)
        x=np.zeros((N,D),np.float32); x[:,0]=32
        perm=g.permutation(N)
        i=0
        for v,count in [(0,2),(2,K//2),(4,K*4)]:
            x[perm[i:i+count],0]=v
            x[perm[i:i+count],1]=r
            i+=count
        y=np.zeros((M,D),np.float32); y[:,0]=2*(np.arange(M)%4)
        rows=np.full((2,M,K),-1,dtype='<i8')
        for i,q in enumerate(y):
            d2=np.sum((x-q)**2,axis=1,dtype=np.float32)
            j=np.flatnonzero(d2<=r*r)[:K] if r>0 else []
            rows[0,i,:len(j)],rows[1,i,:len(j)]=i,j
        spec=ab.REF._mk_case(x,y,r,K,[0,N],[0,M],ignore_same=False,dtype=dt)
        os.environ['RADIUS_TEST_PHASE']=str(phase)
        abes=[]
        for exe in ex:
            out,err=ab.run(exe,spec,str(t/'out.txt'),bn=bn)
            assert out is not None,err
            h,b=out.split(b'\n',1)
            assert int(h)==M*K
            rd=np.fromstring(b.decode(),dtype='<i8',sep=' ')
            assert rd.tobytes()==rows.tobytes(),(dt,D,M,K,bn,phase,r)
            abes.append([tuple(map(int,line.split()[1:])) for line in err.splitlines()
                         if line.startswith('RECYCLE ')])
        assert not abes[0]
        assert len(abes[1])==expect,(abes,expect)
        if expect and M==520:
            assert abes[1][1][0]==512
        print(dt,D,M,K,bn,phase,r,'recycle=',abes[1])
print('18 complete two-row oracle comparisons; shim events do not model races')
