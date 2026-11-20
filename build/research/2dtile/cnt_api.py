# -*- coding: utf-8 -*-
"""[count141] 按 API 分类数"调用次数"，v327 / v331 / v335 三列同表。

目的（lead 2026-11-20 02:15 指令）：
  ① 确认复核读的 GetValue 是不是从"1/点"涨到"3/点"；
  ② 确认本包的**调用次数**是不是真降下来了（设计上应当降；没降说明实现与设计不符）。

口径（全部是本目录桩里的计数器，真机读不到）：
  gath     = Gather 调用次数（解交错）
  dcCalls  = DataCopy(GM->UB) **调用次数**（不是元素数）
  dc       = DataCopy 元素数
  wrmCalls = WholeReduceMax **调用次数**（A+B 两组之和；注意 ST2 里另有按 repeat 计的
             GATE A_calls/B_calls，那个数在块宽变大时会**变大**，不能当调用次数用）
  get      = 标量 GetValue（读 UB）
  getGM    = 标量 GetValue（读 GM，走 GlobalTensor；本仓复核用裸指针 ⇒ 恒 0，只作说明）
  set      = 标量 SetValue（写 UB）
  sf/wait  = SetFlag / WaitFlag 次数（真机上必然成对）
  bar      = PipeBarrier 次数
  vec      = 向量指令调用次数（第 137 炮起的口径：不含 Gather）

用法：python -B build/research/2dtile/cnt_api.py
"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ab2dt as A  # noqa: E402

sys.stdout.reconfigure(errors='replace')

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '_cnt')
KEYS = ('gath', 'dcCalls', 'dc', 'wrmCalls', 'bar', 'sf', 'wait', 'get', 'getGM', 'set', 'vec')


def parse(err):
    d = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 ', 'GATE '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    k, v = it.split('=')
                    d[k] = int(v)
    return d


def one(exe, c):
    raw, err = A.run(exe, c, os.path.join(HERE, '_cnt_out.txt'))
    if raw is None:
        raise RuntimeError(err)
    return parse(err)


def main():
    os.makedirs(OUT, exist_ok=True)
    cases = [
        A.case_of('big-d3-n16385-m520-k4', 16385, 520, 3, 4, 1.5, seed=910),
        A.case_of('big-d2-n4097-m520-k8', 4097, 520, 2, 8, 1.5, seed=911),
        A.case_of('dense-d2-n4097-m33', 4097, 33, 2, 8, 2.0, half=4, seed=350),
        A.case_of('nohit-d2-n4097-m257', 4097, 257, 2, 8, 0.5, nohit=True, seed=501),
        A.case_of('fp16-d3-n4097-m520-k8', 4097, 520, 3, 8, 1.5, dtype='f16', seed=908),
    ]
    cols = [(3, 'v327'), (1, 'v331'), (2, 'v335')]
    exes = {c: A.exe_for(c) for c, _ in cols}

    lines = []
    lines.append('=== [count141] API 调用次数：v327 / v331 / v335（同一个本地桩，同一份用例）===')
    lines.append('    ratio 两列 = v331/v327 与 v335/v327；>1 表示变多。gb 单位=调用次数（除 dc）')
    for name, c in cases:
        d = {tag: one(exes[col], c) for col, tag in cols}
        m = getattr(c, 'm', 0) or getattr(c, 'count_y', 0)
        lines.append('')
        lines.append('-- %s   (m=%s n=%s D=%s K=%s)' % (name, getattr(c, 'm', '?'),
                                                      getattr(c, 'n', '?'), getattr(c, 'd', '?'),
                                                      getattr(c, 'k', '?')))
        for k in KEYS:
            a, b, cc = d['v327'].get(k, 0), d['v331'].get(k, 0), d['v335'].get(k, 0)
            r1 = ('%6.3f' % (b / a)) if a else '   n/a'
            r2 = ('%6.3f' % (cc / a)) if a else '   n/a'
            lines.append('   %-9s v327=%-11d v331=%-11d (%s)  v335=%-11d (%s)'
                         % (k, a, b, r1, cc, r2))
    txt = '\n'.join(lines) + '\n'
    io.open(os.path.join(OUT, 'cnt_api3.txt'), 'w', encoding='utf-8', newline='\n').write(txt)
    print(txt)
    return 0


if __name__ == '__main__':
    sys.exit(main())
