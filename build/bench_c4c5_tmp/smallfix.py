import pathlib,numpy as np
R=pathlib.Path('/tmp/bench_c4c5_40aiv/fix')
for case,m,n,d,dt,radii,oldm in [('c4small',7585,20480,2,np.float32,[.1,.126,2.],20480),('c5small',1515,60000,3,np.float16,[.5,.635,2.],5120)]:
 for r in radii:
  old=R/(case.replace('small','')+'_'+str(r));new=R/(case+'_'+str(r));new.mkdir(exist_ok=True)
  (new/'x.bin').write_bytes((old/'x.bin').read_bytes());y=np.fromfile(old/'y.bin',dt).reshape(oldm,d)[:m];y.tofile(new/'y.bin')
  np.array([0,n],np.int64).tofile(new/'ptrx.bin');np.array([0,m],np.int64).tofile(new/'ptry.bin')
  ref=np.fromfile(old/'ref.bin',np.int64).reshape(2,oldm*64)[:,:m*64].copy();ref.tofile(new/'ref.bin')
 print('SMALL FIXTURE READY',case,m)
