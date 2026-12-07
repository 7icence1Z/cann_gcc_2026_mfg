# -*- coding: utf-8 -*-
"""诊断 devlab 通道：只打印文件名/大小/时间 + checkStatus 的 HTTP 状态与前 300 字，绝不打印 cookie。"""
import json
import pathlib
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
SEC = ROOT / '.secret'
print('--- .secret ---')
for p in sorted(SEC.glob('*')):
    st = p.stat()
    print('%-28s %8d B  mtime %s' % (p.name, st.st_size,
          time.strftime('%Y-%m-%d %H:%M', time.localtime(st.st_mtime))))
sess = SEC / 'webide_session.txt'
if not sess.exists():
    print('MISSING webide_session.txt')
    raise SystemExit(0)
sid = sess.read_text(encoding='utf-8').strip()
print('cookie len =', len(sid), ' head =', sid[:5] + '...')
import requests
HOST = 'https://hidevlab.huawei.com'
GW = '/hidevlabgatewayservice/com.huawei.ipd.hicomputing.lab:hidevlabservice'
ENV = '2123632912856330240'
s = requests.Session()
s.headers.update({'User-Agent': 'Mozilla/5.0', 'Content-Type': 'application/json;charset=UTF-8',
                  'Origin': HOST, 'Cookie': sid})
try:
    r = s.post(HOST + GW + '/hidevlabservice/webIde/checkStatus/' + ENV, data='{}', timeout=30)
    print('HTTP', r.status_code)
    body = r.text[:300]
    print('body:', body)
except Exception as exc:
    print('EXC', type(exc).__name__, exc)
