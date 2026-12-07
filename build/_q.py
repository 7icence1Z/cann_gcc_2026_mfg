"""Read-only forensic query: pull raw judge JSON for a list of sids (no submit)."""
import io, json, sys, os
sys.path.insert(0, 'tools')
import cannjudge as c

SIDS = {
    'v202-faithful': '6afc81646bd0f9be370449ac',
    'v305-row0-census': '6afecdcb85ad43bbe025b318',
    'v306-ordercensus': '6afecfe285ad43bbe029ceee',
    'v307-wrapcensus': '6afed13285ad43bbe02c4505',
    'v308-naivefull': '6afed26585ad43bbe02ed646',
    'v309-selfprobe': '6afed4d385ad43bbe0340f85',
    'v310-batchlocal': '6afed95e85ad43bbe03d8220',
    'v311-xbatch': '6afedae485ad43bbe0409ad2',
    'v313-headfirst': '6afedd9285ad43bbe045fad1',
    'v314-padempty': '6afee0d085ad43bbe04c6c7a',
    'v321-row0poison': '6afefce585ad43bbe08a47cc',
    'v322-unprobe': '6aff01d985ad43bbe094a48e',
    'v323-batchfirst': '6aff05af85ad43bbe09c786f',
    'v324-nospin': '6aff081c85ad43bbe0a0eea5',
}

out = []
for name, sid in SIDS.items():
    try:
        r = c.request('GET', '/api/submissions/%s' % sid)
    except Exception as e:
        out.append('%s %s EXC %s' % (name, sid, e))
        continue
    d = r if isinstance(r, dict) else {}
    if 'data' in d and isinstance(d['data'], dict):
        d = d['data']
    res = d.get('result') or []
    out.append('=== %s  sid=%s  status=%r  score=%r' % (name, sid, d.get('status'), d.get('score')))
    out.append('    keys=' + ','.join(sorted(d.keys())))
    for e in res:
        out.append('    case=%s time=%s prec=%r st=%r score=%r best=%r' % (
            e.get('testcase_id'), e.get('time'), e.get('precision_ratio'),
            e.get('testcase_status'), e.get('score'), e.get('best_time')))
    io.open('build/_q_one.json', 'w', encoding='utf-8').write(json.dumps(d, ensure_ascii=False, indent=1))
io.open('build/_q_out.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
print('done', len(out))
