import io, os, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath('.')
GATE = os.path.join(ROOT,'build','v2059_us4_gate','gate_v2059.py')
src = io.open(GATE, encoding='utf-8').read().replace('sys.exit(main())','GATE_LOADED=True')
G = {'__name__':'g','__file__':GATE}
exec(compile(src,GATE,'exec'), G)
ab=G['ab']
def stat(exe, case, tag, bn=1):
    out = os.path.join(ROOT,'build','v2059_us4_gate','_out_stress','x_%s.txt'%tag)
    raw,err = ab.run(exe,case,out,bn=bn)
    d={}
    for ln in err.split('\n'):
        for pre in ('STAT ','ST2 ','ST3 ','GATE '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k,v=it.split('=')
                        try: d[k]=int(v)
                        except ValueError: pass
    if raw is None: print('CRASH',err[:300])
    return d
def exe_T(pkg):
    G['PKG']=pkg; G['KERNEL']=os.path.join(ROOT,'ops','radius',pkg,'op_kernel','radius.cpp')
    return G['compose']('T')
eN=exe_T('v2059-us4-directcs'); eO=exe_T('v2058-t8-halo2d-ycast')
c=G['mkcase'](448,75,3,17,100.0,'f32',False,4,[0,448],[0,38,75],'us4-c1prof-f32-d3-n448-m75-k17')
sO=stat(eO,c,'O'); sN=stat(eN,c,'N')
for k in sorted(set(sO)|set(sN)):
    a,b=sO.get(k),sN.get(k)
    print('%-10s %8s %8s %s'%(k,a,b,'' if a==b else '<<<'))
