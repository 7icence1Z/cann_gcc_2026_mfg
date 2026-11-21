from pathlib import Path
import shutil,sys,tempfile
import numpy as np
from guard import guard
box,*paths = [Path(x).resolve() for x in sys.argv[1:]]
sys.argv[:] = sys.argv[:1]
with tempfile.TemporaryDirectory() as tmp:
    t=Path(tmp); shutil.copytree(box,t/'s',ignore=shutil.ignore_patterns('_out','__pycache__'))
    p=t/'s'/'suite.py'; ctx={'__file__':str(p)}
    exec(compile(p.read_text().replace('sys.exit(main())',''),str(p),'exec'),ctx)
    ab=ctx['ab']
    for raw in paths:
        ex=[]
        for tag,b in [('base',raw.read_bytes()),('guard',guard(raw.read_bytes()))]:
            p=t/(tag+'.cpp')
            marker=b'    for (int64_t qbase = qs0; qbase < qs1; qbase += QM) {'
            assert b.count(marker)==1
            trace=b'    fprintf(stderr,"QMTRACE %lld\\n",(long long)QM);\n    if (QM == 0) { std::exit(91); }\n'
            p.write_bytes(b.replace(marker,trace+marker))
            ctx['KERNEL']=str(p); ex.append(ctx['compose'](True,raw.stem+tag))
        n,m=256,1; x=np.zeros((n,3),np.float32);y=np.zeros((m,3),np.float32)
        for k in (64,4096,4097,8192):
            c=ab.REF._mk_case(x,y,1,k,[0,n],[0,m],ignore_same=True,dtype='f16')
            want=np.full((2,m,k),-1,dtype='<i8'); j=np.arange(1,min(n,k+1))
            want[0,0,:len(j)]=0
            want[1,0,:len(j)]=j
            states=[]
            for arm,exe in enumerate(ex):
                o,err=ab.run(exe,c,str(t/'out.txt'),bn=1)
                trace=[l for l in err.splitlines() if l.startswith('QMTRACE ')]
                expected=4096//k if k<=4096 else (512 if arm else 0)
                assert trace==[f'QMTRACE {expected}'],(raw,err)
                if expected==0: assert o is None,err
                else:
                    assert o is not None,err
                    _,payload=o.split(b'\n',1)
                    assert np.fromstring(payload.decode(),dtype='<i8',sep=' ').tobytes()==want.tobytes(),(raw,k,arm)
                states.append(expected)
            print(raw.stem,k,'old/new QM',*states,'oracle matches all completing arms')
