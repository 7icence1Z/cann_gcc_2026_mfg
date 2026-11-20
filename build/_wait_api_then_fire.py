# -*- coding: utf-8 -*-
"""等判题平台从 502 恢复，然后发第 20 炮（v236-dgeneric）。最多等 50 min。

用法：python build/_wait_api_then_fire.py
每次探活 1 次（60 s 一轮），成功则 exec build/_fire_v236.py。
"""
import io
import subprocess
import sys
import time

ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, ROOT + r'\tools')
import cannjudge as cj  # noqa: E402

LOG = ROOT + r'\build\_api_wait.log'
old = sys.stderr


def note(msg):
    line = '[%s] %s' % (time.strftime('%H:%M:%S'), msg)
    print(line, flush=True)
    with io.open(LOG, 'a', encoding='utf-8', newline='\n') as f:
        f.write(line + '\n')


deadline = time.time() + 50 * 60
attempt = 0
ok = False
while time.time() < deadline:
    attempt += 1
    try:
        sys.stderr = io.StringIO()          # 吃掉 cannjudge 打的 502 噪声
        r = cj.request('GET', '/api/submissions/6afcf8696bd0f9be37a6d989')
        sys.stderr = old
        note('API 恢复（第 %d 次探活），status=%s' % (attempt, r.get('status')))
        ok = True
        break
    except Exception as e:  # noqa: BLE001
        sys.stderr = old
        note('第 %d 次探活失败: %s' % (attempt, type(e).__name__))
        time.sleep(60)

if not ok:
    note('等了 50 min 平台还没恢复，放弃本轮')
    sys.exit(3)

p = subprocess.run([sys.executable, ROOT + r'\build\_fire_v236.py'], cwd=ROOT)
n = p.returncode
with io.open(LOG, 'a', encoding='utf-8', newline='\n') as f:
    f.write('fire rc = %d\n' % n)
note('fire 结束 rc=%d' % n)
sys.exit(n)
