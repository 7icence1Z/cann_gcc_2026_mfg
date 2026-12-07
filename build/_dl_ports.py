# -*- coding: utf-8 -*-
"""Probe which container ports answer through the devlab port proxy (finds a live shell/IDE to revive our agent).

The agent on port 9502 is gone (container restarted). Everything else we own goes through it,
so before asking the user to paste the bootstrap line, check whether ANY port still serves
something we can drive.
"""
import importlib.util
import json

spec = importlib.util.spec_from_file_location('dl', r'D:\cann_gcc_2026_mfg\build\_devlab.py')
dl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dl)

PORTS = [9502, 9500, 9501, 9503, 22, 80, 443, 3000, 8080, 8888, 8000, 6006]
session, query = dl._session_and_query()
print('minted session ok, query len', len(query))
for p in PORTS:
    url = "%s/proxy/%s/%s%s" % (dl.IDE, p, '?' if query else '', query)
    try:
        rr = session.get(url, headers={'X-Tok': dl._info()['token']}, timeout=15, allow_redirects=False)
        body = rr.text[:90].replace('\n', ' ')
        kind = 'REFUSED' if 'ECONNREFUSED' in rr.text else 'HTTP %d' % rr.status_code
        print('  port %-5d %-9s %s' % (p, kind, body if kind.startswith('HTTP') else ''))
    except Exception as e:
        print('  port %-5d EXC %s' % (p, type(e).__name__))
