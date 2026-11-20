import io, json, os, re

base = r'refs\算子库_JSONL数据集\算子库_JSONL'
out = io.open(r'build\research\_scan_q3.txt', 'w', encoding='utf-8')
for fn in ['index.jsonl', 'docs_analysis.jsonl', 'code_cann.jsonl',
           'code_elec.jsonl', 'code_s5s6_2024.jsonl', 'code_skill.jsonl']:
    p = os.path.join(base, fn)
    n = 0
    keys = None
    rad_paths = []
    ball = 0
    ballk = 0
    for line in io.open(p, encoding='utf-8', errors='replace'):
        n += 1
        d = json.loads(line)
        if keys is None:
            keys = list(d.keys())
            out.write('%s keys=%s\n' % (fn, keys))
        pa = d.get('path') or ''
        if fn == 'code_cann.jsonl':
            if 'radius' in pa and pa not in rad_paths:
                rad_paths.append(pa)
            if 'ball_query' in pa:
                ball += 1
                if '/op_kernel/' in pa:
                    ballk += 1
    out.write('%s records=%d radius_paths=%d ball_query_paths=%d ball_op_kernel=%d\n'
              % (fn, n, len(rad_paths), ball, ballk))
    for pa in rad_paths:
        out.write('   RAD %s\n' % pa[-110:])
out.close()
print('ok')
