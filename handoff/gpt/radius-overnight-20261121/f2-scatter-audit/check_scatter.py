"""Pinned v504 production-arm replay; instrumentation writes only host stderr."""
from pathlib import Path
import hashlib, shutil, sys, tempfile
import numpy as np

sandbox, kernel = (Path(p).resolve() for p in sys.argv[1:3])
patched = '--cpu-repair' in sys.argv[3:]
sys.argv[:] = sys.argv[:1]
b = kernel.read_bytes()
assert hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest() == ("71e11a500ccadd14b4f14f7dd793354aaba45f32" if patched else "3755c0048b887bcf53baedcd5658409fb25f3052")
old = 'if ((int64_t)q0 != ln || (int64_t)q1 != ln || (int64_t)q2 != ln) { return false; }'
if patched:
    old = 'if (q0 != q1 || q0 != q2 || (uint64_t)used + q0 > (uint64_t)ln) { return false; }'
new = '''if ((int64_t)q0 != ln || (int64_t)q1 != ln || (int64_t)q2 != ln) {
                fprintf(stderr, "F2 scatter fallback: base=%lld bucket=%lld local=%llu global=%lld\\n",
                        (long long)nbase, (long long)c, (unsigned long long)q0, (long long)ln);
                return false;
            }'''
s = b.decode()
assert s.count(old) == 1
s = s.replace(old,new) if not patched else s
old = '    // ================= ④ 查询'
assert s.count(old) == 1
s = s.replace(old,'    fprintf(stderr, "F2 scan entered\\n");\n' + old)
with tempfile.TemporaryDirectory() as tmp:
    t=Path(tmp)
    shutil.copytree(sandbox,t/'sandbox',ignore=shutil.ignore_patterns('_out','__pycache__'))
    p=t/'sandbox'/'suite.py'
    ctx={'__file__':str(p)}
    exec(compile(p.read_text().replace('sys.exit(main())',''),str(p),'exec'),ctx)
    src=t/'trace.cpp'; src.write_text(s)
    ctx['KERNEL']=str(src)
    exe=ctx['compose'](True,'f2trace')
    ab=ctx['ab']
    for n in (2048,4096,4224,6144):
        x=np.zeros((n,2),np.float32)
        x[:,1]=np.arange(n)%16
        # Reverse IDs inside one tile's input pattern: ensure stability uses global j.
        if n == 6144: x[2048:4096,1] = x[2048:4096,1][::-1].copy()
        # The first block yields only 25 hits per query: repaired output must cross tile boundaries.
        x[(np.arange(n)//16)%128 >= 25,0] = 2.0
        y=np.zeros((16,2),np.float32)
        y[:,1]=np.arange(16)
        sp=ab.REF._mk_case(x,y,.25,64,[0,n],[0,16],ignore_same=False,dtype='f32')
        o,err=ab.run(exe,sp,str(t/'out.txt'),bn=1)
        assert o is not None,err
        _,payload=o.split(b'\n',1)
        rv=np.fromstring(payload.decode(),dtype='<i8',sep=' ').reshape(2,16,64)
        want=np.full_like(rv,-1)
        for qi in range(16):
            j=np.flatnonzero((x[:,0]==0)&(x[:,1]==qi))[:64]
            want[0,qi,:len(j)]=qi
            want[1,qi,:len(j)]=j
        assert np.array_equal(rv,want)
        log=[x for x in err.splitlines() if x.startswith('F2 ')]
        print(n,*log)
        if n == 2048 or patched: assert log == ['F2 scan entered'],log
        else: assert any('fallback' in r for r in log) and 'F2 scan entered' not in log,log
