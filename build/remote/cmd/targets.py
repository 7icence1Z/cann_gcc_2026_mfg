# -*- coding: utf-8 -*-
"""干净地读 CDP target 列表（避开 PowerShell 对 JSON 数组的解包陷阱）。"""
import json
import sys
import urllib.request

opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
with opener.open('http://127.0.0.1:9222/json/list', timeout=8) as r:
    targets = json.load(r)

print('targets = %d' % len(targets))
for i, t in enumerate(targets):
    print('[%d] type=%s' % (i, t.get('type')))
    print('     title=%r' % (t.get('title', '')[:60],))
    print('     url=%s' % (t.get('url', '')[:150],))
    print('     id=%s' % t.get('id'))

pages = [t for t in targets if t.get('type') == 'page']
print()
print('PAGE_COUNT=%d' % len(pages))
for t in pages:
    if 'webide' in t.get('url', ''):
        print('WEBIDE_TID=%s' % t['id'])
