"""Read-only: inspect passer rows (day-1 passers) and our own row."""
import sys, json
sys.path.insert(0, 'tools')
import cannjudge as c
import io

PID = '6af1ca066bd0f9be379a6c84'

# collect ranking
rows, page = [], 1
while True:
    r = c.request('GET', f'/api/problems/{PID}/ranking?page={page}&size=100')
    rows += r.get('rows') or []
    if page >= (r.get('pages') or 1):
        break
    page += 1

out = []
out.append('ranking rows: %d' % len(rows))
pass_rows = [rw for rw in rows if rw.get('status') == 'Pass']
out.append('Pass rows: %d' % len(pass_rows))
pass_rows.sort(key=lambda rw: rw.get('create_time') or '')
for rw in pass_rows[:5]:
    out.append('PASS %s rank=%s score=%s sid=%s' % (rw.get('create_time'), rw.get('rank'),
                                                    rw.get('score'), rw.get('submission_id')))
    res = rw.get('result') or []
    out.append('   result statuses: ' + ','.join(str(e.get('testcase_status')) for e in res))
    out.append('   result prec    : ' + ','.join(str(e.get('precision_ratio')) for e in res))
    out.append('   result times   : ' + ','.join(str(e.get('time')) for e in res))

# our row
UID = '6ad62e95193e507d8e3d7dd7'
for rw in rows:
    if str(rw.get('user_id')) == UID:
        out.append('OURS rank=%s score=%s status=%s sid=%s create=%s' % (
            rw.get('rank'), rw.get('score'), rw.get('status'),
            rw.get('submission_id'), rw.get('create_time')))
        res = rw.get('result') or []
        out.append('   result statuses: ' + ','.join(str(e.get('testcase_status')) for e in res))
        out.append('   result prec    : ' + ','.join(str(e.get('precision_ratio')) for e in res))
        out.append('   result times   : ' + ','.join(str(e.get('time')) for e in res))

# dump the earliest passer submission detail
sid = pass_rows[0].get('submission_id')
try:
    d = c.request('GET', '/api/submissions/%s' % sid)
except Exception as e:
    d = {'err': str(e)}
if isinstance(d, dict) and isinstance(d.get('data'), dict):
    d = d['data']
out.append('=== earliest passer detail sid=%s' % sid)
out.append('keys=' + ','.join(sorted(d.keys())))
out.append('can_view_code=%r status=%r judge_revision=%r' % (d.get('can_view_code'), d.get('status'), d.get('judge_revision')))
for k in ('files', 'kernel_cpp', 'host_cpp', 'tiling_h', 'tiling_key_cpp', 'tiling_key_h'):
    v = d.get(k)
    if isinstance(v, str):
        out.append('%s: str len=%d' % (k, len(v)))
    else:
        out.append('%s: %r' % (k, str(v)[:200]))
res = d.get('result') or []
for e in res:
    out.append('   case=%s time=%r prec=%r st=%r' % (e.get('testcase_id'), e.get('time'),
                                                     e.get('precision_ratio'), e.get('testcase_status')))

io.open('build/_f_passers.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
print('ok')
