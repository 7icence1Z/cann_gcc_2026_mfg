from pathlib import Path
import importlib.util, sys, json, time, hashlib
sys.stdout.reconfigure(encoding='utf-8')
R=Path(__file__).resolve().parents[1];O=R/'build/v2625_checks';pkg=R/'ops/radius/v2625-batch-contract'
sp=importlib.util.spec_from_file_location('cj',R/'tools/cannjudge.py');cj=importlib.util.module_from_spec(sp);sp.loader.exec_module(cj)
assert json.loads((O/'results.json').read_text())['result']=='PASS'
assert len(json.loads((O/'target_results.json').read_text())['pass'])==10
assert not (O/'submission_attempt.json').exists(), 'Do not resend an unknown submission'
files=cj.collect_registry_files(str(pkg));assert set(files)=={'host_cpp','kernel_cpp','tiling_h','tiling_key_h'}
assert sum(len(v.encode()) for v in files.values())<390000
payload={'problemId':cj.problem_id('radius'),'userId':cj.uid_from_cookie(cj.cookie()),**files}
(O/'submission_attempt.json').write_text(json.dumps({'package':pkg.name,'time':time.time(),'hashes':{k:hashlib.sha256(v.encode()).hexdigest() for k,v in files.items()}}),encoding='utf8')
r=cj.request('POST','/api/submissions/submit',payload)
(O/'submit_receipt.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
data=r.get('data') or {};sid=r.get('_id') or r.get('id') or data.get('_id') or data.get('submissionId')
print('SUBMISSION_ID',sid,flush=True);assert sid,'No submission id; inspect receipt, do not resend'
notes=pkg/'NOTES.md';s=notes.read_text(encoding='utf8');notes.write_bytes((s.replace('sid：未发。','sid：`'+str(sid)+'`。')).encode())
for attempt in range(181):
 raw=cj.request('GET','/api/submissions/'+str(sid));st=str(raw.get('status',''));print('STATUS',st,flush=True)
 if st.lower() not in ('','pending','running','queued','judging','compiling'):
  (O/'judge_raw.json').write_text(json.dumps(raw,ensure_ascii=False,indent=2),encoding='utf8')
  matches={k:raw.get(k)==v for k,v in files.items() if k in raw}
  brief={'sid':sid,'status':st,'public_only':raw.get('public_only'),'source_matches':matches,'result':[{'index':i+1,**{k:c.get(k) for k in ['testcase_id','testcase_status','precision_ratio','time','msg']}} for i,c in enumerate(raw.get('result',[]))]}
  (O/'judge_brief.json').write_text(json.dumps(brief,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(brief,ensure_ascii=False,indent=2),flush=True)
  s=notes.read_text(encoding='utf8');notes.write_bytes((s+'\n平台结果：`'+st+'`。原始回执 `build/v2625_checks/judge_raw.json`；逐点摘要 `build/v2625_checks/judge_brief.json`。\n').encode());break
 time.sleep(10)
else:raise RuntimeError('Waiting deadline reached; resume GET only, never resend')
