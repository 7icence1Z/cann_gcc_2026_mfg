# -*- coding: utf-8 -*-
"""入口级普查：把 `KernelRadius<DT>::Process()` 也实例化进来，量「tiling 解码 + 路由 + spin」这段机器码。

为什么另做一个：`census.py` 的驱动只调 `RadiusRunRange<DD,FP16>(a)`，**从不**碰 `Process()`
  ⇒ 入口段（bid/bn/q0/q1、多批路由、`if (td_.spin != 0u)` 计时尺）**完全不进 `.text`**，
  于是 `census.py` 对 `spin` 这一刀给 0 字节 —— 那是**假 0**，不是真 0。

做法：驱动里直接构造 `KernelRadius<float>`、`Init` + `SetTiling` + `Process()`，
  强制实例化整条入口链（`Process` 在 [CORE] 段内，`SetTiling`/`Init` 在 [CORE-END] 之后）。

用法： python -B build/devlab/slim/entry_census.py [v373-ntab v379-slim ...]
"""
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, HERE)
import census as C   # noqa: E402

DRV = """// 入口级驱动（自动生成）：实例化 KernelRadius<float>::Process 整条链
extern "C" void slim_entry(RadiusTilingData* t, GM_ADDR x, GM_ADDR y,
                           GM_ADDR px, GM_ADDR py, GM_ADDR o) {
    KernelRadius<float> op;
    op.Init(x, y, px, py, o);
    op.SetTiling(*t);
    op.Process();
}
"""


def build(pkg, tag):
    src = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    core = C.A.SIM.extract_core(src)
    parts = ['// entry census :: %s' % pkg] + C.HEAD + [core, DRV, '']
    tu = os.path.join(HERE, '_b', 'e_%s.cpp' % tag)
    os.makedirs(os.path.dirname(tu), exist_ok=True)
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    return tu, len(core)


def main():
    prev = None
    for pkg in (sys.argv[1:] or ['v373-ntab', 'v379-slim']):
        tag = pkg.replace('-', '_')
        tu, cl = build(pkg, tag)
        obj, p = C.compile_obj(tu, 'e_' + tag)
        if p.returncode != 0:
            print('!! %s compile fail\n%s' % (pkg, (p.stderr or '')[:1200]))
            continue
        ts = C.text_size(obj)
        syms = C.symbols(obj)
        print('=== %-14s core=%6d  .text=%6d  fn=%6d  symbols=%d'
              % (pkg, cl, ts, C.fn_total(syms), len(syms)))
        for sz, typ, s in syms[:10]:
            if typ in ('T', 't', 'W', 'w'):
                print('    %6d  %s' % (sz, C.short(s)))
        if prev:
            print('    Δ vs %s: core %+d B, .text %+d B' % (prev[0], cl - prev[1], ts - prev[2]))
        prev = (pkg, cl, ts)


main()
