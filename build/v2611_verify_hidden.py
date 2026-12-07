from pathlib import Path
import sys,importlib.util,subprocess,itertools,json,numpy as np
sys.stdout.reconfigure(encoding='utf-8')
R=Path(__file__).resolve().parents[1]; O=R/'build/v2611_checks'; O.mkdir(exist_ok=True)
sp=importlib.util.spec_from_file_location('hs',R/'tools/radius_hostsim.py'); hs=importlib.util.module_from_spec(sp);sp.loader.exec_module(hs)
exes={}
for pkg in ['v324-nospin','v2611-hidden-fix']:
 s=(R/'ops/radius'/pkg/'op_kernel/radius.cpp').read_text(encoding='utf-8');core=hs.extract_core(str(R/'ops/radius'/pkg/'op_kernel/radius.cpp'))
 drv=hs.DRIVER[:hs.DRIVER.index('int main(')].replace('__SEG_ASSIGN__','').replace('__QBLK_ASSIGN__','').replace('__G_CAPR__','1000').replace('__G_SEG__','1').replace('__G_POLICY__','0')
 begin=drv.index('        // G_SEG=1');end=drv.index('        a.x = xp;',begin)
 routing='a.probe = (a.bx > 1); a.bhead = false;' if pkg=='v2611-hidden-fix' else 'bool gate = ((a.bx>1 || a.by>1) && (c.fp16 || c.K>=64 || c.D>=3) && c.N<131072); a.probe = !(a.bx<=1 && a.by<=1 && c.M*c.K==2400) && !gate; a.bhead = gate;'
 drv=drv[:begin]+'''        a.bx=c.px.size()-1; a.by=c.py.size()-1; a.n=c.N;
        a.q0=c.M*bid/bn; a.q1=c.M*(bid+1)/bn;
        a.r=c.r; a.r2=c.r>0 ? c.r*c.r : 0; a.ignSame=c.ign;
        a.seg=(a.bx>1 || a.by>1);
        '''+routing+'\n'+drv[end:]
 tu=O/(pkg+'.cpp');exe=O/(pkg+'.exe')
 tu.write_bytes((hs.PRELUDE+hs.HELPER+hs.HALF_REF+core+drv+hs.IO_MAIN).encode())
 p=subprocess.run([r'C:\mingw64\bin\g++.exe','-O2','-std=c++17','-w',str(tu),'-o',str(exe)],capture_output=True,text=True,encoding='utf-8',errors='replace')
 if p.returncode: print(p.stderr);sys.exit(1)
 exes[pkg]=exe
rows=[];regress=[];oldok=newok=improved=0
rng=np.random.default_rng(2611)
for ix,(dt,d,k,bx,by,r,ign) in enumerate(itertools.product(['f32','f16'],[2,3],[1,8,64], [1,3],[1,4],[-1.,0.,.75,2.], [False,True])):
 n=13;m=9
 x=rng.integers(-2,3,(n,d)).astype(np.float32)/2;y=rng.integers(-2,3,(m,d)).astype(np.float32)/2
 y[0]=x[0]
 px=np.linspace(0,n,bx+1,dtype=np.int64);py=np.linspace(0,m,by+1,dtype=np.int64)
 # Exercise empty x batch too.
 if bx==3 and ix%3==0:px[1]=px[2]
 typ=np.float16 if dt=='f16' else np.float32
 case=O/'case.txt';out=O/'out.txt'
 case.write_bytes((f'{n} {m} {d} {k} {int(ign)} {dt} {r} {bx} {by}\n'+' '.join(map(str,px))+'\n'+' '.join(map(str,py))+'\n'+x.astype(typ).tobytes().hex()+'\n'+y.astype(typ).tobytes().hex()+'\n').encode())
 exp=np.full((2,m*k),-1,dtype=np.int64)
 for i in range(m):
  if r<=0:continue
  delta=x-y[i];dist=delta[:,0]*delta[:,0]+delta[:,1]*delta[:,1]
  if d==3:dist=dist+delta[:,2]*delta[:,2]
  hit=[j for j in range(n) if dist[j]<=r*r and not (ign and i==j)]
  b=min(np.searchsorted(py,i,side='right')-1,by-1)
  if bx>1 and b<bx and px[b+1]>px[b]:
   c=sum(px[b]<=j<px[b+1] for j in hit)
   seq=hit[:min(c,k)]+[j for j in hit if j>=px[b+1]]+[j for j in hit if j<px[b]]
  elif b<bx and bx>1:seq=[j for j in hit if j>=px[b]]+[j for j in hit if j<px[b]]
  else:seq=hit
  seq=seq[:k];exp[0,i*k:i*k+len(seq)]=i;exp[1,i*k:i*k+len(seq)]=seq
 good=[]
 for pkg,exe in exes.items():
  p=subprocess.run([str(exe),str(case),str(out),str([1,40][ix%2])],capture_output=True,text=True,encoding='utf-8',errors='replace')
  vals=np.fromstring(out.read_text(),sep=' ',dtype=np.int64)[1:] if p.returncode==0 else np.array([])
  good.append(vals.shape==exp.ravel().shape and np.array_equal(vals,exp.ravel()))
 oldok+=good[0];newok+=good[1];improved+=good[1] and not good[0]
 if good[0] and not good[1]:regress.append(ix)
 rows.append({'index':ix,'case':[dt,d,k,bx,by,r,ign],'parent_pass':bool(good[0]),'candidate_pass':bool(good[1])})
summary={'cases':len(rows),'parent_pass':int(oldok),'candidate_pass':int(newok),'improved':int(improved),'regressions':regress,'oracle':'requested v313 for bx>1; full scan beyond bx; r<=0 empty; bn alternates 1/40','limits':'core simulation; routing from inspected SetTiling; no NPU timing or full entry/cache model'}
(O/'results.json').write_bytes(json.dumps({'summary':summary,'rows':rows},indent=2).encode());print(json.dumps(summary,indent=2));sys.exit(0 if newok==len(rows) and not regress else 1)
