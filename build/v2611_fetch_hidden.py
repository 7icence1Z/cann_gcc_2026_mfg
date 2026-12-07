from pathlib import Path
import importlib.util,json
r=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('cj',r/'tools/cannjudge.py');c=importlib.util.module_from_spec(s);s.loader.exec_module(c)
sid='6b151a2685ad43bbe09a56a2';raw=c.request('GET','/api/submissions/'+sid)
(r/'build/v2611_checks/judge_raw.json').write_bytes(json.dumps(raw,ensure_ascii=False,indent=2).encode('utf-8'))
print(json.dumps({'sid':sid,'status':raw.get('status'),'score':raw.get('score'),'result_count':len(raw.get('result') or []),'public':[{'index':i,'verdict':x.get('testcase_status'),'precision_ratio':x.get('precision_ratio'),'time_us':x.get('time')} for i,x in enumerate((raw.get('result') or [])[:8])]},indent=2))
