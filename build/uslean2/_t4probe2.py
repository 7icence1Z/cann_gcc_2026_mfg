# -*- coding: utf-8 -*-
"""一次性探针包 `ops/radius/zz-c3t4probe`（**用完即删，绝不提交**）—— 第二版，带计数器。

回答 lead 的四问：
  Q1 `RadiusUbDirect` 对 c3 是 `false`（让位）还是 `true`（抢走）？   → `[UBD]` 行
  Q2 `RadiusTile4Scan` 对 c3 是 `true`（接管）还是 `false`？          → `[T4]` 行
  Q3 两边「每（查询×块）单元」与 `GetValue`（V→S）次数各多少？      → `[CNT]` 行（进程退出时打一次）
  Q4 （host 侧，本机跑不了）`csr_shaped` 的判定值与 key 选择 → 见 NOTES 的解析账

插入点全部按**父包行号 + 唯一片段**双断言，且限定在函数区间内（L1043 与 L1459 文本相同，靠行号区分）。
"""
import hashlib
import io
import os
import shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2335-us4-fma')
DST = os.path.join(ROOT, 'ops', 'radius', 'zz-c3t4probe')

CNT = '''static long g_gs_blk = 0, g_gs_q = 0, g_gs_vs = 0, g_gs_gm = 0;
static long g_t4_blk = 0, g_t4_q = 0, g_t4_vs = 0, g_t4_gm = 0;
static long g_ubd = 0, g_ubd_true = 0, g_t4_call = 0, g_t4_true = 0;
struct C3T4Dump {
    ~C3T4Dump() {
        std::fprintf(stderr, "[CNT] gs blk=%ld qxf=%ld vs=%ld gm=%ld | "
                             "t4 blk=%ld qxf=%ld vs=%ld gm=%ld | "
                             "ubd call=%ld true=%ld | t4 call=%ld true=%ld\\n",
                     g_gs_blk, g_gs_q, g_gs_vs, g_gs_gm,
                     g_t4_blk, g_t4_q, g_t4_vs, g_t4_gm,
                     g_ubd, g_ubd_true, g_t4_call, g_t4_true);
    }
};
static C3T4Dump g_c3t4dump;
'''

# (父包行号, 该行唯一片段, 'before'|'after', 插入文本)
INS = [
    # ---- RadiusGridScan（L819-1263）----
    (1043, 'GatherMask(c0.template ReinterpretCast<int32_t>(), rawI,', 'before', '++g_gs_gm;'),
    (1046, 'GatherMask(c1.template ReinterpretCast<int32_t>(), rawI,', 'before', '++g_gs_gm;'),
    (1113, 'GatherMask(sel, ix.template ReinterpretCast<int32_t>(),', 'before', '++g_gs_gm;'),
    (1006, 'for (int64_t nbase = lo; nbase < hi && remain > 0; nbase += NB) {', 'after', '++g_gs_blk;'),
    (1087, 'for (int64_t q = 0; q < nq; ++q) {', 'after', '++g_gs_q;'),
    (1088, 'if (qfl.GetValue((uint32_t)q) != 0u) { continue; }', 'before', '++g_gs_vs;'),
    # ---- RadiusTile4Scan（L1264-1712）----
    (1459, 'GatherMask(c0.template ReinterpretCast<int32_t>(), rawI,', 'before', '++g_t4_gm;'),
    (1462, 'GatherMask(c1.template ReinterpretCast<int32_t>(), rawI,', 'before', '++g_t4_gm;'),
    (1535, 'GatherMask(selt, ix.template ReinterpretCast<int32_t>(), mkt,', 'before', '++g_t4_gm;'),
    (1615, 'GatherMask(jseq, poolq, jmq, true, PST,', 'before', '++g_t4_gm;'),
    (1622, 'GatherMask(iseq, jseq, jmq, true, PST,', 'before', '++g_t4_gm;'),
    (1434, 'for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {', 'after', '++g_t4_blk;'),
    (1490, 'for (int64_t q = 0; q < cnq; ) {', 'after', '++g_t4_q;'),
    (1498, 'y0v[na] = qy0.GetValue((uint32_t)q);', 'before', '++g_t4_vs;'),
] + [
    # ---- RadiusTile4Scan 逐闸报点：哪个 `return false` 真的被打中 ----
    (ln, 'return false;', 'before',
     'std::fprintf(stderr, "[T4G] L%d hit\\n");' % ln)
    for ln in (1274, 1275, 1276, 1277, 1278, 1279, 1280, 1281, 1285, 1286,
               1287, 1288, 1289, 1290, 1294, 1295, 1336)
] + [
    # 阈值打印：tailCap / SEQB / qchunk / wEnd
    (1331, 'if (tailCap <= SEQB', 'before',
     'std::fprintf(stderr, "[T4U] tailCap=%u SEQB=%u PST=%u MST=%u ubEnd=%u qchunk=%lld nblk=%u\\n", '
     '(unsigned)tailCap, (unsigned)SEQB, (unsigned)PST, (unsigned)MST, (unsigned)ubEnd, '
     '(long long)qchunk, (unsigned)nblk);'),
    (1344, 'if (wEnd > (188u * 1024u))', 'before',
     'std::fprintf(stderr, "[T4U] wEnd=%u lim=%u\\n", (unsigned)wEnd, (unsigned)(188u * 1024u));'),
]


def main():
    if os.path.exists(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    p = os.path.join(DST, 'op_kernel', 'radius.cpp')
    s = io.open(p, encoding='utf-8').read()
    assert '\r' not in s

    # ③ 先做**行号定位**的计数器插入（此时行号 = 父包行号，off = 0，自底向上不影响未处理行）
    L = s.split('\n')
    for ln, frag, where, text in sorted(INS, key=lambda t: -t[0]):
        i = ln - 1
        assert frag in L[i], 'line %d: %r 不含 %r' % (ln, L[i][:80], frag[:50])
        j = i + 1 if where == 'after' else i
        L.insert(j, text)
    s = '\n'.join(L)

    # 之后再按片段替换（行号已不重要）
    s = s.replace('#include "kernel_operator.h"',
                  '#include "kernel_operator.h"\n#include <cstdio>   // [probe-only] 本地 shim TU 用', 1)
    s = s.replace('// ======== [CORE-BEGIN] ========',
                  '// ======== [CORE-BEGIN] ========\n' + CNT, 1)
    assert 'C3T4Dump' in s.split('// ======== [CORE-END]')[0], 'CNT 必须在 CORE 区内'

    # ① UbDirect 临时对所有 !SMALL_US 打开（模拟 USE_CSR=0 的 fp16 后果）
    old = ('    if constexpr (!SMALL_US && (!USE_CSR || (!FP16 && DD == 2))) {\n'
           '        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
           '    }')
    assert s.count(old) == 1
    s = s.replace(old,
                  '    if constexpr (!SMALL_US) {            // [probe] 原式: (!USE_CSR || (!FP16 && DD == 2))\n'
                  '        ++g_ubd;\n'
                  '        const bool ubd = RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\n'
                  '        if (ubd) { ++g_ubd_true; }\n'
                  '        std::fprintf(stderr, "[UBD] ret=%d fp16=%d DD=%d nq=%d n=%lld k=%lld m=%lld\\n",\n'
                  '                     (int)ubd, (int)FP16, (int)DD, (int)(qs1 - qs0),\n'
                  '                     (long long)a.n, (long long)a.k, (long long)a.m);\n'
                  '        if (ubd) { return; }\n'
                  '    }')

    # ② Tile4Scan 两处 `if constexpr (!USE_CSR)` 临时放开
    for dtag, dd, fn in (('fp32', 'false', 'false'), ('fp16', 'true', 'true')):
        old = ('            if constexpr (!USE_CSR) {\n'
               '                if (RadiusTile4Scan<DD, %s>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
               '            }' % fn)
        assert s.count(old) == 1, dtag
        s = s.replace(old,
                      '            if constexpr (true) {              // [probe] 原式: (!USE_CSR)\n'
                      '                ++g_t4_call;\n'
                      '                const bool t4 = RadiusTile4Scan<DD, %s>(a, qs0, qs1, a0, b0, a1, b1);\n'
                      '                if (t4) { ++g_t4_true; }\n'
                      '                std::fprintf(stderr, "[T4] %s ret=%%d nq=%%d n=%%lld k=%%lld\\n",\n'
                      '                             (int)t4, (int)(qs1 - qs0), (long long)a.n, (long long)a.k);\n'
                      '                if (t4) { return; }\n'
                      '            }' % (fn, dtag))

    # ③ 计数器已插完（见上），此处只剩两处 constexpr 放开

    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
    print('wrote', p, len(s.encode('utf-8')), 'B md5', hashlib.md5(s.encode('utf-8')).hexdigest())
    print('CRLF', s.count('\r'))


if __name__ == '__main__':
    main()
