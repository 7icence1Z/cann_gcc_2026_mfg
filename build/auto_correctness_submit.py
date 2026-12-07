"""Single-shot submission and GET-only terminal waiting, scoped to a new package/check directory."""
from pathlib import Path
import sys, importlib.util, json, hashlib, time
sys.stdout.reconfigure(encoding='utf-8')
R=Path(__file__).resolve().parents[1]
pkg=R/'ops/radius'/sys.argv[1]; O=R/'build'/sys.argv[2]
assert pkg.is_dir() and O.is_dir()
sp=importlib.util.spec_from_file_location('cj',R/'tools/cannjudge.py');cj=importlib.util.module_from_spec(sp);sp.loader.exec_module(cj)
files=cj.collect_registry_files(str(pkg));assert len(files)==4 and all(files.values())
assert sum(len(v.encode('utf-8')) for v in files.values())<390000
attempt=O/'submission_attempt.json'; receipt=O/'submit_receipt.json'
if attempt.exists():
 assert receipt.exists(),'Unknown POST outcome: inspect platform before any retry'
 r=json.loads(receipt.read_text(encoding='utf-8'))
else:
 attempt.write_text(json.dumps({'package':pkg.name,'time':time.time(),'sha256':{k:hashlib.sha256(v.encode()).hexdigest() for k,v in files.items()}},indent=2),encoding='utf-8')
 r=cj.request('POST','/api/submissions/submit',{'problemId':cj.problem_id('radius'),'userId':cj.uid_from_cookie(cj.cookie()),**files})
 receipt.write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf-8')
d=r.get('data') or {};sid=r.get('_id') or r.get('id') or d.get('_id') or d.get('submissionId');assert sid,'No sid: do not resend'
print('SID',sid,flush=True)
for _ in range(181):
 raw=cj.request('GET','/api/submissions/'+str(sid));st=str(raw.get('status',''));print('STATUS',st,flush=True)
 if st.lower() not in ('','pending','queued','running','judging','compiling'):
  (O/'judge_raw.json').write_text(json.dumps(raw,ensure_ascii=False,indent=2),encoding='utf-8')
  brief={'sid':sid,'status':st,'public_only':raw.get('public_only'),'source_matches':{k:raw.get(k)==v for k,v in files.items()},'results':[{'index':i+1,**{k:c.get(k) for k in ['testcase_status','precision_ratio','time','msg']}} for i,c in enumerate(raw.get('result',[]))]}
  (O/'judge_brief.json').write_text(json.dumps(brief,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(brief,ensure_ascii=False,indent=2),flush=True);break
 time.sleep(10)
else:raise RuntimeError('GET waiting deadline; continue GET, no new POST')
