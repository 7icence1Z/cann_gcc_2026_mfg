# -*- coding: utf-8 -*-
"""us4 floor probe: 从 v2323 生成 /workspace/us4 用的**探针包**（不动原包）。

唯一变量（对原包）：
  1. tiling 末尾追加 `us4var`（host 读环境变量 US4_VAR 写入）——只在探针里存在。
  2. host 读环境变量 US4_BD 覆盖 blockDim。
  3. kernel 三处早退：
       us4var==1：tiling 读完立即 return（= 入口地板 A）
       us4var==2：`RadiusSmallDirect` prep 完成后 return（= B）
       us4var==3：每个查询算完 d2 + CompareScalar 后 continue（= C）
  4. `--dead` 时另加 ~96 KB 死代码函数（never called，用于 I-cache/体积冷热对照）。

用法：
  python -X utf8 -B build/us4f_patch.py            # -> build/us4_src_probe/
  python -X utf8 -B build/us4f_patch.py --dead     # -> build/us4_src_probe_dead/
"""
import hashlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', os.environ.get('US4SRC', 'v2323-v2202-best'))
DEAD = '--dead' in sys.argv
MIN = '--min' in sys.argv
NOTIL = '--notil' in sys.argv
_SUF = '_dead' if DEAD else ('_min' if MIN else ('_notil' if NOTIL else ''))
OUT = os.environ.get('US4OUT') or os.path.join(ROOT, 'build', 'us4_src_probe' + _SUF)

K = 'op_kernel/radius.cpp'
H = 'op_host/radius.cpp'
T = 'op_kernel/radius_tiling.h'


def rd(rel):
    with io.open(os.path.join(SRC, rel), encoding='utf-8', newline='') as f:
        return f.read().replace('\r\n', '\n')


def rep(txt, old, new, tag):
    c = txt.count(old)
    assert c == 1, 'anchor %s hit %d' % (tag, c)
    return txt.replace(old, new)


def main():
    k = rd(K)
    h = rd(H)
    t = rd(T)
    md5s = {}
    for rel in (K, H, T):
        md5s[rel] = hashlib.md5(rd(rel).encode('utf-8')).hexdigest()

    # ---------- tiling header ----------
    t = rep(t,
            '    uint32_t qblk;\n};',
            '    uint32_t qblk;\n'
            '    // [us4-probe] 探针变体号（0 = 原样）。只在 build/us4_src_probe 里存在。\n'
            '    uint32_t us4var;\n};', 'tiling-field')

    # ---------- host ----------
    h = rep(h, '#include "register/op_def_registry.h"',
            '#include <cstdlib>\n#include "register/op_def_registry.h"', 'host-include')
    h = rep(h, '        tiling->qblk = qblk;',
            '        tiling->qblk = qblk;\n'
            '        {   // [us4-probe] 变体号：只从 host 环境变量取\n'
            '            const char *us4v = std::getenv("US4_VAR");\n'
            '            tiling->us4var = (us4v != nullptr) ? (uint32_t)std::atoi(us4v) : 0u;\n'
            '        }', 'host-var')
    h = rep(h, '        context->SetBlockDim(block_dim);',
            '        context->SetBlockDim(block_dim);\n'
            '        {   // [us4-probe] blockDim 强制覆盖（t0(B) 曲线用）\n'
            '            const char *us4bd = std::getenv("US4_BD");\n'
            '            if (us4bd != nullptr) {\n'
            '                const int v = std::atoi(us4bd);\n'
            '                if (v > 0) { block_dim = v; context->SetBlockDim((int32_t)v); }\n'
            '            }\n'
            '        }', 'host-bd')

    # ---------- kernel ----------
    k = rep(k, '    int64_t bid = 0;\n};',
            '    int64_t bid = 0;\n'
            '    int64_t us4var = 0;   // [us4-probe] 0 = 原样\n};', 'args-field')
    k = rep(k, '    uint32_t tvQblk;\n',
            '    uint32_t tvQblk;\n    uint32_t tvVar = 0u;   // [us4-probe]\n', 'tvdecl')
    k = rep(k, '        tvQblk = tilUb.GetValue(11u);',
            '        tvQblk = tilUb.GetValue(11u);\n        tvVar  = tilUb.GetValue(12u);', 'tvread')
    k = rep(k,
            'static_assert(sizeof(RadiusTilingData) == 48u, "v1923: RadiusTilingData 必须是 12 x 4 B");',
            'static_assert(sizeof(RadiusTilingData) == 52u, "us4-probe: 13 x 4 B");', 'sizeof')
    # A：tiling 读完即 return（入口地板）
    k = rep(k, '        tvVar  = tilUb.GetValue(12u);\n    }\n#ifdef RADIUS_HAVE_VEC\n    if constexpr (SMALL_US) {',
            '        tvVar  = tilUb.GetValue(12u);\n    }\n'
            '    if (tvVar == 1u) { return; }   // [us4-probe] A = 入口地板\n'
            '#ifdef RADIUS_HAVE_VEC\n    if constexpr (SMALL_US) {', 'var1')
    if MIN:
        # MIN：读完 tiling 无条件 return ⇒ 其后全部成为死代码（= 最小体积空核）
        k = rep(k, '    if (tvVar == 1u) { return; }   // [us4-probe] A = 入口地板',
                '    return;   // [us4-probe] MIN：读完 tiling 即无条件返回，其后全部死代码', 'min')
    if NOTIL:
        # NOTIL：连 tiling 都不读就 return ⇒ 分离「launch」与「tiling 拷贝」
        k = rep(k, '    float tvR2;\n    float tvR;\n\n    {\n        LocalTensor<uint32_t> tilUb',
                '    float tvR2;\n    float tvR;\n'
                '    return;   // [us4-probe] NOTIL：一行 tiling 都不读就返回\n'
                '    {\n        LocalTensor<uint32_t> tilUb', 'notil')
    k = rep(k, '                    fa.o1 = fa.o0 + ze;',
            '                    fa.o1 = fa.o0 + ze;\n'
            '                    fa.us4var = (int64_t)tvVar;   // [us4-probe]', 'fa-var')
    # B：prep 完成即 return
    k = rep(k, '    int64_t qseg = nq;      // 本段的查询上界（相对 `qs0`）',
            '    if (a.us4var == 2) { return true; }   // [us4-probe] B = prep 后 return\n'
            '    int64_t qseg = nq;      // 本段的查询上界（相对 `qs0`）', 'var2')
    # C：每条查询算完 d2 + CompareScalar(+预填) 后 continue
    k = rep(k, '        if (!segA) {\n        PipeBarrier<PIPE_V>();                       // 预填 → GatherMask',
            '        if (a.us4var == 3) { continue; }   // [us4-probe] C = 算术+比较后跳出压实\n'
            '        if (!segA) {\n        PipeBarrier<PIPE_V>();                       // 预填 → GatherMask', 'var3')
    if DEAD:
        body = []
        for i in range(8000):
            body.append('    a = a * 1.0001f + %d.5f;' % (i % 97))
        dead = ('// [us4-probe] 死代码：由 tvVar==99 的运行时条件守住，永不执行；\n'
                '// 用运行时条件（不是 used 属性）是为了让编译器**没法**把它删掉。\n'
                '__aicore__ __attribute__((noinline)) static float Us4DeadCode(int32_t t) {\n'
                '    float a = (float)(int32_t)t;\n' + '\n'.join(body) + '\n    return a;\n}\n\n')
        k = rep(k, 'template <typename DT_X, bool SMALL_US, bool USE_CSR>\n__global__ __aicore__ void radius(',
                dead + 'template <typename DT_X, bool SMALL_US, bool USE_CSR>\n__global__ __aicore__ void radius(',
                'dead')
        k = rep(k, '    if (tvVar == 1u) { return; }   // [us4-probe] A = 入口地板',
                '    if (tvVar == 99u) { (void)Us4DeadCode((int32_t)tvVar + 7); }   // [us4-probe] 体积税探针\n'
                '    if (tvVar == 1u) { return; }   // [us4-probe] A = 入口地板', 'deadcall')

    os.makedirs(os.path.join(OUT, 'op_kernel'), exist_ok=True)
    os.makedirs(os.path.join(OUT, 'op_host'), exist_ok=True)
    for rel, txt in ((K, k), (H, h), (T, t)):
        p = os.path.join(OUT, rel)
        with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(txt)
        raw = io.open(p, 'rb').read()
        print('%-28s %8d B  crlf=%d  md5=%s' % (rel, len(raw), raw.count(b'\r\n'),
                                                hashlib.md5(raw).hexdigest()))
    print('OUT', OUT, 'DEAD', DEAD)
    for rel in (K, H, T):
        print('  src md5 %-28s %s' % (rel, md5s[rel]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
