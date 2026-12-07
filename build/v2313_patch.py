# -*- coding: utf-8 -*-
"""v2313 压测断言块改写：把"允许 fall"改成"fall 必须是容量强制"（可反证）。"""
import io

P = 'build/v2313_stress.py'
s = io.open(P, encoding='utf-8', newline='').read()

start = s.find('    pm, pv, pnd, pax, pS, plb = predict(c)')
end = s.find('    nres = [v[1]')
assert start > 0 and end > start

new = '''    pm, pv, pnd, pax, pS, plb = predict(c)
    #   `fall` **只允许一种成因**：本核本段的驻留集真的放不进 UB（`nRes + gt > RES`）。
    #   ⇒ 每个 `[FQ3OVF]` 事件都断言 `nRes <= RES` 且 `nRes + gt > RES`（可反证，不是"允许它 fall 就算过"）。
    #   `fall` 只影响那**一段**的查询（改扫全部 `n` 点），不再整臂让位、也不再翻段号重来
    #   —— 重试要靠行级幂等，实测会丢查询（`Snq < m`）⇒ 已收回。
    for b_, nr, gt, hd in ovf:
        if nr > 6912:
            bad.append('ovf时nRes=%d>RES' % nr)
        if nr + gt <= 6912:
            bad.append('无容量压力的ovf(bid=%d nRes=%d gt=%d)' % (b_, nr, gt))
        if hd != 1:
            bad.append('ovf时hard!=1')
    if len(g) != S.BN:
        bad.append('gate=%d/%d' % (len(g), S.BN))
    if len(geo) != S.BN:
        bad.append('geo=%d/%d' % (len(geo), S.BN))
    if pm == 'degenerate' or float(c.r) <= 0.0:
        if geo:
            bad.append('应让位却进了臂')
    else:
        #   **零漏查询**：半开段窗首尾相接 ⇒ 每个查询恰好被认领一次，与是否 fall 无关。
        snq = sum(v[1] for v in nq)
        if snq != m:
            bad.append('Snq=%d!=m=%d' % (snq, m))
        if arm and any(v[1] % 16 for v in arm):
            bad.append('nRes%16')
        if arm and max(v[1] for v in arm) > 6912:
            bad.append('nRes>RES')
        if geo:
            vals = set(geo.values())
            if len(vals) != 1:
                bad.append('几何随bid变(%d 种)' % len(vals))
            else:
                e = next(iter(vals))
                if (e[1], e[2], e[3], e[4], e[5]) != (pnd[0], pnd[1], pnd[2], pax, pS):
                    bad.append('几何预测%s≠实测%s' % ((pnd[0], pnd[1], pnd[2], pax, pS),
                                                    (e[1], e[2], e[3], e[4], e[5])))
                if abs(e[0] - int(pv)) > 2:
                    bad.append('est预测%d≠实测%d' % (int(pv), e[0]))
                segn = {}
                for b_, nr, fl in arm:
                    segn[b_] = segn.get(b_, 0) + 1
                if segn:
                    mx = max(segn.values())
                    if mx > e[5]:
                        bad.append('段数%d>S=%d' % (mx, e[5]))
                    if not ovf and set(segn.values()) != {e[5]}:
                        bad.append('无fall却段数%s!=%d' % (sorted(set(segn.values())), e[5]))

'''
s = s[:start] + new + s[end:]

old_tail = "             (('OK(lb已超RES⇒fall为必然)' % ()) if infeasible else 'OK') if not bad else 'FAIL:' + ','.join(bad)))"
new_tail = ("             (('OK(fall=%d,全为容量强制)' % sum(v[2] for v in arm)) if sum(v[2] for v in arm)"
            " else 'OK(零fall)') if not bad else 'FAIL:' + ','.join(bad)))")
assert s.count(old_tail) == 1, s.count(old_tail)
s = s.replace(old_tail, new_tail)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('run1 rewritten: %d B' % len(s.encode('utf-8')))
