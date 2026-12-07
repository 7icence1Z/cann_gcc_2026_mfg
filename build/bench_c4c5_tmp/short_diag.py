import pathlib,subprocess,os,json,time
R=pathlib.Path('/tmp/bench_c4c5_40aiv');AH='/usr/local/Ascend/cann-9.2.1/aarch64-linux';results=[]
checks=[('v2597-c3vec','c5small',1515,60000,3,.5,'fp16'),('v2606-c5fast','c5small',1515,60000,3,.5,'fp16'),('v2597-c3vec','c4small',7585,20480,2,.1,'fp32'),('v2599-c4cellub','c4small',7585,20480,2,.1,'fp32'),('v2597-unclamped','c4small',7585,20480,2,.1,'fp32')]
for tag,case,m,n,d,r,dt in checks:
 I=R/'inst'/tag/'install/vendors/customize';env=os.environ.copy();env['ASCEND_CUSTOM_OPP_PATH']=str(I);env['LD_LIBRARY_PATH']=str(I/'op_api/lib')+':'+AH+'/lib64:'+env.get('LD_LIBRARY_PATH','')
 log=R/'logs'/f'short_{tag}_{case}.log';out=R/'results'/f'{tag}_{case}_{r}.bin'
 cmd=['timeout','-k','3','25',str(R/'driver'),str(m),'64',str(n),str(d),str(r),'3',str(R/'fix'/f'{case}_{r}'),dt,'0',str(out)]
 print('BEGIN',tag,case,time.time(),flush=True)
 with log.open('w') as f:
  f.write('CMD '+repr(cmd)+'\n');f.flush();p=subprocess.run(cmd,env=env,stdout=f,stderr=subprocess.STDOUT)
 item=dict(tag=tag,case=case,m=m,n=n,D=d,r=r,rc=p.returncode,log=str(log),output=str(out),output_exists=out.exists());results.append(item);(R/'results/short_summary.json').write_text(json.dumps(results,indent=2));print('END',json.dumps(item),flush=True)
print('DONE',flush=True)
