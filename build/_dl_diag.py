# -*- coding: utf-8 -*-
"""Diagnose the devlab channel: print the raw checkStatus response so we know whether
the console cookie is the problem (401) or something else."""
import json
import importlib.util
import sys

spec = importlib.util.spec_from_file_location('dl', r'D:\cann_gcc_2026_mfg\build\_devlab.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

sid = m.SESSION_FILE.read_text(encoding='utf-8').strip()
print('cookie head :', sid[:24], '... len', len(sid))
print('agent info  :', m.INFO_FILE.read_text(encoding='utf-8')[:200])

url = 'https://online-sz01.hicomputing.huawei.com/api/devlab/checkStatus'
headers = {
    'Accept': 'application/json, text/plain, */*',
    'Content-Type': 'application/json;charset=UTF-8',
    'Cookie': sid,
}
try:
    rr = m.session.post(url, headers=headers, data=json.dumps({}), timeout=30)
    print('http', rr.status_code)
    print('body', rr.text[:400])
except Exception as e:
    print('EXC', type(e).__name__, e)
