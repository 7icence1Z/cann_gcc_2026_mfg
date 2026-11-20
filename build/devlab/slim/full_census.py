# -*- coding: utf-8 -*-
"""整文件级普查：把**整个** `radius.cpp`（不只 [CORE] 段）编进来，量真镜像的机器码。

为什么必须要这一层：`census.py` 只抽 `[CORE-BEGIN]..[CORE-END]`（v379 = L104..L789），
  而 **CORE 段之后还有 `KernelRadius::Init/SetTiling/Process` 与入口 `radius<DT_X>`**
  （v379 L790-1012，约 22% 的源文件）——`Process` 里就是 tiling 解码、bid/bn/q0/q1、
  多批路由、以及 v319 计时尺（`td_.spin`）。这层**从来没有任何本地度量**。

做法：PRELUDE + shim + tiling 头 + **整份 radius.cpp** + 驱动（构造 KernelRadius<float> 并 Process）。
若 AscendC 宏在 shim 里没有替身，就补最小替身。

用法： python -B build/devlab/slim/full_census.py [v373-ntab v379-slim ...]
"""
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, HERE)
import census as C   # noqa: E402

STUB = r"""
// ---- 最小替身：真机上由 AscendC 框架提供，本机只为「能编过」 ----
#ifndef __gm__
#define __gm__
#endif
#ifndef __aicore__
#define __aicore__
#endif
#ifndef __global__
#define __global__
#endif
#ifndef ASCENDC_CPU_DEBUG
typedef unsigned char* GM_ADDR_DEF;
#endif
#ifndef GM_ADDR
typedef uint8_t* GM_ADDR;
#endif
#ifndef KERNEL_TASK_TYPE_DEFAULT
#define KERNEL_TASK_TYPE_DEFAULT(x) ((void)0)
#endif
#ifndef KERNEL_TYPE_AIV_ONLY
#define KERNEL_TYPE_AIV_ONLY 0
#endif
#ifndef REGISTER_TILING_DEFAULT
#define REGISTER_TILING_DEFAULT(x) ((void)0)
#endif
#ifndef GET_TILING_DATA_WITH_STRUCT
#define GET_TILING_DATA_WITH_STRUCT(T, var, p) T var = *reinterpret_cast<T*>(p)
#endif
static inline uint32_t GetBlockNum() { return 1u; }
static inline uint32_t GetBlockIdx() { return 0u; }
"""

DRV = """// 整文件级驱动（自动生成）：实例化 KernelRadius<float> + KernelRadius<half> 两条入口链
extern "C" void slim_entry_f32(RadiusTilingData* t, GM_ADDR x, GM_ADDR y,
                               GM_ADDR px, GM_ADDR py, GM_ADDR o) {
    KernelRadius<float> op;
    op.Init(x, y, px, py, o);
    op.SetTiling(*t);
    op.Process();
}
extern "C" void slim_entry_f16(RadiusTilingData* t, GM_ADDR x, GM_ADDR y,
                               GM_ADDR px, GM_ADDR py, GM_ADDR o) {
    KernelRadius<half> op;
    op.Init(x, y, px, py, o);
    op.SetTiling(*t);
    op.Process();
}
"""


def build(pkg, tag):
    base = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel')
    src = io.open(os.path.join(base, 'radius.cpp'), encoding='utf-8', errors='replace').read()
    # 去掉真实 #include（本地用 STUB + 粘贴的 tiling 头代替）
    src = re.sub(r'^\s*#\s*include\s+[<"][^>"]*[>"]\s*$', '', src, flags=re.M)
    th = io.open(os.path.join(base, 'radius_tiling.h'), encoding='utf-8',
                 errors='replace').read()
    th = re.sub(r'^\s*#\s*(include|pragma)[^\n]*\n', '', th, flags=re.M)
    parts = ['// full census :: %s' % pkg] + C.HEAD + [STUB, th, src, DRV, '']
    tu = os.path.join(HERE, '_b', 'f_%s.cpp' % tag)
    os.makedirs(os.path.dirname(tu), exist_ok=True)
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    return tu, len(src.encode('utf-8'))


def main():
    prev = None
    for pkg in (sys.argv[1:] or ['v373-ntab', 'v379-slim']):
        tag = pkg.replace('-', '_')
        tu, cl = build(pkg, tag)
        obj, p = C.compile_obj(tu, 'f_' + tag)
        if p.returncode != 0:
            err = (p.stderr or '')
            print('!! %s compile fail\n%s' % (pkg, err[:1600]))
            continue
        ts = C.text_size(obj)
        syms = C.symbols(obj)
        print('=== %-14s whole=%6d  .text=%6d  fn=%6d  symbols=%d'
              % (pkg, cl, ts, C.fn_total(syms), len(syms)))
        for sz, typ, s in syms[:10]:
            if typ in ('T', 't', 'W', 'w'):
                print('    %6d  %s' % (sz, C.short(s)))
        if prev:
            print('    Δ vs %s: src %+d B, .text %+d B' % (prev[0], cl - prev[1], ts - prev[2]))
        prev = (pkg, cl, ts)


if __name__ == '__main__':
    main()

