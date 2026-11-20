# -*- coding: utf-8 -*-
"""读一发真机（sid）→ 逐格表 + 衍生分数。

用法： python -B build/_read_shot.py <sid>      （传 latest 取最近一发）

真机字段（2026-11-20 实测自 `/api/submissions/<sid>`）：
  data.result[i] = {testcase_id, time(µs), precision_ratio, testcase_status, score, type, best_time}
  ⇒ **每格自带 best_time（= 该格当下的官方 tbest）**，不必去读历史快照。
纪律：`precision` 打原文；分数一律标「衍生」；逐格给 `t/tbest` 与相对参考发的绝对变化。
"""
import json, math, os, sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\cann_gcc_2026_mfg\tools')
import cannjudge as cj

LN15 = math.log(1.5)
REF = [46.247, 17.203, 2042.967, 12646.850, 10340.127, 9675.800, 56.607, 13.537]  # 第 144 炮 v332（8/8）


def main():
    sid = sys.argv[1] if len(sys.argv) > 1 else 'latest'
    if sid == 'latest':
        # latest 走台账末行（`/api/submissions?limit=1` 这个端点在 2026-11-20 06:0x 返回 404）
        _lp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           'build', 'shotlog.tsv')
        _last = open(_lp, encoding='utf-8').read().rstrip('\n').split('\n')[-1]
        sid = _last.split('\t')[2]
        print('latest = %s  (%s)' % (sid, _last.split('\t')[1]))
    dd = cj.request('GET', '/api/submissions/%s' % sid)
    dd = dd.get('data', dd)
    res = dd.get('result') or []
    print('sid    = %s' % sid)
    print('time   = %s' % dd.get('create_time'))
    print('status = %s   judge_revision = %s' % (dd.get('status'), dd.get('judge_revision')))
    print('files  = %s' % {k: len(str(dd.get(k) or '')) for k in ('kernel_cpp', 'host_cpp', 'tiling_h', 'tiling_key_h')})
    print()
    print('| 用例 | testcase_status | µs | precision_ratio | tbest µs | t/tbest | 第144炮 µs | Δ倍数 | 衍生分 |')
    print('|---|---|---|---|---|---|---|---|---|')
    tot, n = 0.0, 0
    for i, it in enumerate(res, 1):
        st = it.get('testcase_status')
        us = float(it.get('time') or 0.0)
        prec = it.get('precision_ratio')
        tb = float(it.get('best_time') or 0.0)
        if us > 0 and tb > 0:
            ratio = us / tb
            s = 100.0 / (1.0 + math.log(ratio) / LN15)
            tot += s
            n += 1
            print('| %d | %s | %.3f | %s | %.3f | **%.2f×** | %.3f | %+.2f× | %.2f |' %
                  (i, st, us, prec, tb, ratio, REF[i - 1], ratio - REF[i - 1] / tb, s))
        else:
            print('| %d | %s | — | %s | %.3f | — | %.3f | — | — |' % (i, st, prec, tb, REF[i - 1]))
    # 同刻基线：用**本次回传的同一批 tbest** 重算第 144 炮的衍生均分（tbest 是跑步机，
    #   拿台账里旧快照的 15.77 直接比会白吃亏/白占便宜）。
    rtot, rn = 0.0, 0
    for i, it in enumerate(res, 1):
        tb = float(it.get('best_time') or 0.0)
        if tb > 0:
            rtot += 100.0 / (1.0 + math.log(REF[i - 1] / tb) / LN15)
            rn += 1
    print('\n**衍生均分（%d/%d 格有读数）= %.2f**' % (n, len(res), tot / max(n, 1)))
    if rn:
        print('同刻 tbest 下第 144 炮的衍生均分 = %.2f（%d 格）⇒ 本发相对基线 %+.2f'
              % (rtot / rn, rn, tot / max(n, 1) - rtot / rn))


main()
