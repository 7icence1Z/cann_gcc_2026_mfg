# -*- coding: utf-8 -*-
"""v2446-uslean32 插桩探针（变异测试）：
把 lean 臂的 o0 行首槽故意改成 -7，再跑全套 34 用例。
- 若 c1/c7（以及其它命中闸门的 D=3 小 shape）**FAIL**、其余不动 ⇒ 证明新函数真执行并独占了落盘；
- 若仍全 PASS ⇒ 新函数没跑，本包等于没改。
跑完自动恢复原文件并校验 md5。用法：python -B build/uslean32/probe.py
"""
import hashlib, io, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
KER = os.path.join(ROOT, 'ops', 'radius', 'v2446-uslean32', 'op_kernel', 'radius.cpp')
BAK = os.path.join(HERE, '_radius_kernel.bak')

ANCH = """        Cast(o0i, ft, RoundMode::CAST_ROUND, (int32_t)tot);
        Cast(o0l, o0i, RoundMode::CAST_NONE, (int32_t)tot);"""
POISON = """        Cast(o0i, ft, RoundMode::CAST_ROUND, (int32_t)tot);
        if (gs == qs0) {                       // [PROBE] 故意毒化本核首行首槽
            SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);
            o0i.SetValue(0u, (int32_t)-7);
            SetFlag<HardEvent::S_V>(0); WaitFlag<HardEvent::S_V>(0);
        }
        Cast(o0l, o0i, RoundMode::CAST_NONE, (int32_t)tot);"""


def md5(p):
    return hashlib.md5(io.open(p, 'rb').read()).hexdigest()


def main():
    good = md5(KER)
    src = io.open(KER, 'r', encoding='utf-8', newline='').read()
    assert src.count(ANCH) == 1, 'probe 锚点 %d' % src.count(ANCH)
    io.open(BAK, 'wb').write(io.open(KER, 'rb').read())
    out = src.replace(ANCH, POISON, 1)
    io.open(KER, 'w', encoding='utf-8', newline='\n').write(out)
    print('[probe] 原 md5', good, '-> 注入后', md5(KER))
    r = subprocess.run([sys.executable, '-B',
                        os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'),
                        'v2446-uslean32'], cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    body = (r.stdout or '') + (r.stderr or '')
    io.open(os.path.join(HERE, 'probe_run.log'), 'w', encoding='utf-8', newline='\n').write(body)
    keep = ('c1-d3', 'c7-d3', 'dense-d3', '用例', 'RESULT', 'FAIL', '不一致')
    for ln in body.splitlines():
        if any(k in ln for k in keep):
            print(ln)
    io.open(KER, 'wb').write(io.open(BAK, 'rb').read())
    print('[probe] 已恢复，md5', md5(KER), 'OK' if md5(KER) == good else 'BAD')


main()
