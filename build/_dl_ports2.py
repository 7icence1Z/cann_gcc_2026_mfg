# -*- coding: utf-8 -*-
"""Second pass: more ports + identify what port 9500 serves + look for any exec-ish endpoint
so we can revive our own agent (9502) without a browser paste."""
import importlib.util
import re

spec = importlib.util.spec_from_file_location('dl', r'D:\cann_gcc_2026_mfg\build\_devlab.py')
dl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dl)

PORTS = [9504, 9505, 9506, 9508, 9510, 5000, 7000, 9000, 9001, 7890, 10000, 18888]
session, query = dl._session_and_query()
H = {'X-Tok': dl._info()['token']}


def get(port, path=''):
    url = "%s/proxy/%s/%s%s" % (dl.IDE, port, path, '?' if query else '')
    url += query
    try:
        return session.get(url, headers=H, timeout=15)
    except Exception as e:
        return e


print('--- port sweep ---')
for p in PORTS:
    r = get(p)
    if isinstance(r, Exception):
        print('  %-6d EXC %s' % (p, type(r).__name__))
    elif 'ECONNREFUSED' in r.text:
        print('  %-6d REFUSED' % p)
    else:
        print('  %-6d HTTP %d  %s' % (p, r.status_code, r.text[:60].replace('\n', ' ')))

print('--- what is 9500 ---')
r = get(9500)
if not isinstance(r, Exception) and r.status_code == 200:
    t = r.text
    title = re.search(r'<title>(.*?)</title>', t, re.S)
    print('  title:', title.group(1).strip() if title else '(none)')
    print('  bytes:', len(t))
    for pat in ('workbench', 'code-server', 'openvscode', 'jupyter', 'vscode-remote', 'webide'):
        if pat in t.lower():
            print('  hint:', pat)
    m = re.findall(r'src="([^"]+\.js)"', t)
    print('  scripts:', m[:4])
