"""Check exact output on simulated owner counts. The shim cannot model races."""
import shutil
import sys
import tempfile
from pathlib import Path
import numpy as np
from fixture import N,M,D,R,build

sandbox,base,arm=map(lambda p:Path(p).resolve(),sys.argv[1:])
sys.argv[:]=sys.argv[:1]
with tempfile.TemporaryDirectory(prefix='vs-check-') as tmp:
    t=Path(tmp)
    box=t/'sandbox'
    shutil.copytree(sandbox,box,ignore=shutil.ignore_patterns('_out','__pycache__'))
    script=box/'suite.py'
    s=script.read_text(encoding='utf-8')
    assert s.count("sys.exit(main())")==1
    ctx={'__file__':str(script)}
    exec(compile(s.replace('sys.exit(main())',''),str(script),'exec'),ctx)
    ab=ctx['ab']
    for i,kernel in enumerate((base,arm)):
        ctx['KERNEL']=str(kernel)
        exe=ctx['compose'](True,f'Vs{i}')
        for dt in ('fp32','fp16'):
            v,k=build(dt)
            raw='<f4' if dt=='fp32' else '<f2'
            x,y=[np.frombuffer(v[key],raw).reshape(-1,D).astype(np.float32)
                 for key in ('x.bin','y.bin')]
            spec=ab.REF._mk_case(x,y,float(R),k,[0,N],[0,M],ignore_same=False,
                                  dtype='f32' if dt=='fp32' else 'f16')
            for bn in (1,4,40):
                out,err=ab.run(exe,spec,str(t/'out.txt'),bn=bn)
                assert out is not None,err
                hdr, data = out.split(b'\n', 1)
                assert int(hdr) == M*k
                z=np.fromstring(data.decode(),dtype='<i8',sep=' ')
                assert z.tobytes()==v['ref.bin'],(kernel,dt,bn)
                print(f'PASS {kernel.name} {dt} owners={bn} bytes={z.nbytes}')
print('12 full two-row replay comparisons; CPU only; no hazard evidence')
