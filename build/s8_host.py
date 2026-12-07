# -*- coding: utf-8 -*-
"""s8_host · op_host 侧 `cap`（⇒ blockDim ⇒ nq）的原文抽出 + 同进程 A/B（不碰 NPU）。

为什么必须另建这一道：
  `run_suite.py` / `gate_kentry.py` / `nqbug_probe.py` **三道具都不跑 `op_host`** ——
  它们各自在驱动里硬编码 `bn`（1 / 20 / 40）直接调 kernel。本包的复合变量之二
  （`nq <= kNqTarget`）100% 落在 host，三道具对它**零覆盖**（AGENTS §9 ⑳ 同类）。

做法（与 `build/v2119_verify.py` 同一套办法）：
  ① 从父包与子包的 `op_host/radius.cpp` 里逐字抽出 `[v2093 · L1]` 到 `if (cap < block_dim)` 之间的原文；
  ② 各包成一个函数放进**同一个 TU**，喂同一批 (m, n, k, d, bx, by, r, SMALL_US, wide_axis, block_dim)；
  ③ 打印两包的最终核数、以及由它反算的 `nq = ceil(m/blockDim)`；
  ④ 额外把 `kNqTarget` 扫成 5 / 6 / 7 三档（供"一行切换"时选值）。

跑法：python -X utf8 -B build/s8_host.py
"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2358-s8'
BASE = 'v2354-ubal'
OUTD = os.path.join(ROOT, 'build', 's8_host')
os.makedirs(OUTD, exist_ok=True)
GXX = r'C:\mingw64\bin\g++.exe'
MK_A = '[v2093 \u00b7 L1]'
END_A = 'if (cap < block_dim)'
FAIL = []


def extract_cap(host_path):
    lines = io.open(host_path, encoding='utf-8').read().split('\n')
    i0 = None
    for i, l in enumerate(lines):
        if MK_A in l:
            i0 = i
            break
    if i0 is None:
        raise SystemExit('找不到起点标记: %s' % host_path)
    for j in range(i0, len(lines)):
        if END_A in lines[j]:
            return '\n'.join(lines[i0:j])
    raise SystemExit('找不到收尾行: %s' % host_path)


FUNC_HEAD = '''
static int cap_of_%(tag)s(int64_t m, int64_t n, int64_t k, int64_t d,
                          int64_t bx, int64_t by, float r,
                          uint32_t SMALL_US, ge::DataType dtype_x,
                          bool wide_axis, int32_t bdim) {
    const int32_t block_dim = bdim;
    (void)n; (void)k; (void)d; (void)r; (void)bx; (void)by; (void)dtype_x; (void)SMALL_US;
'''


def cid_of(tag, nq):
    return tag.replace('-', '_') + ('' if nq is None else ('_t' + str(nq)))


def build(exe_tag, variants):
    """variants = [(tag, host_path, nq_target_or_None), ...]"""
    src = ['#include <cstdio>', '#include <cstdint>',
           'namespace ge { enum DataType { DT_FLOAT = 0, DT_FLOAT16 = 1 }; }']
    for tag, path, nq in variants:
        blk = extract_cap(path)
        extra = ''
        if nq is not None:
            # 逐字抽出后只把旋钮常量换成本函数内的同名局部量（其余一字不动）
            if 'kNqTarget' not in blk:
                FAIL.append('%s 抽出块里看不到 kNqTarget（抽错块了）' % tag)
            extra = '    const int64_t kNqTarget = ' + str(nq) + ';   // 包内 op_host 的原文取值\n'
        src += [FUNC_HEAD % {'tag': cid_of(tag, nq)} + extra, blk,
                '    return (cap < block_dim) ? cap : block_dim;', '}', '']
    # main：读一行形状，打印各 variant 的最终核数 + nq
    n = len(variants)
    src += ['int main() {',
            '  long long _m,_n,_k,_d,_bx,_by,_su,_wd,_f16,_bd; double _r;',
            '  const char *f = "%lld %lld %lld %lld %lld %lld %lf %lld %lld %lld %lld";',
            '  while (scanf(f, &_m,&_n,&_k,&_d,&_bx,&_by,&_r,&_su,&_wd,&_f16,&_bd) == 11) {',
            '    const ge::DataType dt = (_f16 != 0) ? ge::DT_FLOAT16 : ge::DT_FLOAT;',
            '    int v[%d];' % n]
    for i, (tag, _, vnq) in enumerate(variants):
        src.append('    v[%d] = cap_of_%s(_m,_n,_k,_d,_bx,_by,(float)_r,'
                   '(uint32_t)_su,dt,_wd!=0,(int32_t)_bd);' % (i, cid_of(tag, vnq)))
    src.append('    printf("%lld", _m);')
    src.append('    for (int i = 0; i < ' + str(n) + '; ++i) { '
               'const long long b = v[i]; const long long q = (b > 0) ? ((_m + b - 1) / b) : -1; '
               'printf(" %lld/%lld", b, q); }')
    src.append('    printf("\\n");')
    src += ['  }', '  return 0;', '}']
    tu = os.path.join(OUTD, '_hostcap_%s.cpp' % exe_tag)
    exe = os.path.join(OUTD, '_hostcap_%s.exe' % exe_tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(src))
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        FAIL.append('抽出块编译失败: ' + ((p.stderr or '') + (p.stdout or ''))[-900:])
        return None
    return exe


def run(exe, items):
    buf = ['%d %d %d %d %d %d %.6f %d %d %d %d' % it for it in items]
    p = subprocess.run([exe], input='\n'.join(buf) + '\n', capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    rows = []
    for ln in p.stdout.strip().split('\n'):
        f = ln.split()
        if len(f) >= 2:
            rows.append((int(f[0]), [tuple(int(x) for x in t.split('/')) for t in f[1:]]))
    return rows


# 形状表：m, n, k, d, bx, by, r, SMALL_US, wide_axis, f16, block_dim(=min(AIV48, m) 或 40)
def items(bd_ms, bd_us):
    out = []
    for m in (1, 2, 3, 19, 20, 21, 28, 40, 41, 42, 43, 48, 63, 64, 65, 75, 77, 96, 128, 1000, 5100):
        if m >= 8192:
            continue
        # µs 四格：SMALL_US=1 / wide_axis=0 / block_dim = min(48, m)
        out.append((m, 1024, 32, 3, 1, 1, 2.08, 1, 0, 0, min(48, m)))
        # ms 四格：SMALL_US=0 / wide_axis=1 / block_dim = 40
        out.append((m, 20000, 64, 3, 1, 1, 2.08, 0, 1, 0, bd_ms))
    return out


def main():
    vec_base = [(BASE, os.path.join(ROOT, 'ops', 'radius', BASE, 'op_host', 'radius.cpp'), None)]
    pb = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
    exe2 = build('ab', vec_base + [(PKG, pb, 7)])
    if exe2 is None:
        print('\n'.join(FAIL))
        return
    exe3 = build('scan', [(PKG, pb, 5), (PKG, pb, 6), (PKG, pb, 7)])
    if exe3 is None:
        print('\n'.join(FAIL))
        return
    print('=' * 116)
    print('[s8_host] op_host `cap` → blockDim → nq   （原文抽出、同 TU A/B；三道具都不覆盖这一段）')
    print('=' * 116)
    print('  %-6s %-3s | %-14s | %-14s | %s'
          % ('m', '轴', 'base B / nq', 's8 B / nq', 'kNqTarget 5 / 6 / 7 的 B/nq'))
    print('  ' + '-' * 112)
    its = items(40, 20)
    rows2 = run(exe2, its)
    rows3 = run(exe3, its)
    ms_bad = 0
    hi_bad = 0
    nq_bad = 0
    for k, ((m, pair), (_, sc)) in enumerate(zip(rows2, rows3)):
        bB, bq = pair[0]
        sB, sq = pair[1]
        axis = 'µs' if (k % 2 == 0) else 'ms'
        scs = '  '.join('%d/%d' % t for t in sc)
        flag = ''
        if axis == 'ms' and (bB, bq) != (sB, sq):
            flag += '  <== ms 档被动了！'
            ms_bad += 1
        # 生效区（m ∈ [64,140]）：本段必须把 nq 压到**恰好** 7（`m < 64` 由门挡住、`m > 140` 时
        # `capT >= 21 > cap <= 20` 本段不生效 ⇒ 这两区 nq 必须与 base 逐位相同）。
        if axis == 'µs' and 64 <= m <= 140:
            if sq != 7:
                flag += '  <== 生效区 nq 不是 7！'
                nq_bad += 1
        elif (bB, bq) != (sB, sq):
            flag += '  <== 不该动的形状被动了！'
            hi_bad += 1
        print('  %-6d %-3s | %-14s | %-14s | %s%s'
              % (m, axis, '%d / %d' % (bB, bq), '%d / %d' % (sB, sq), scs, flag))
    print()
    print('  说明：同一 `m` 两行 —— 第一行 µs 档（n=1024 / wide_axis=0 / block_dim=min(AIV=48,m)），')
    print('        第二行 ms 档（n=20000 / wide_axis=1 / block_dim=40）。')
    print('  判据：① ms 档两包必须逐位相同；② µs 档生效区 m ∈ [64,140] 的 `nq` 必须恰为 7；')
    print('        ③ 生效区之外的形状（m<64、m>140、含全部 ms 档）必须与 base 逐位相同。')
    print('  ms 档被动的行数 = %d（必须 0） / 生效区 nq != 7 的行数 = %d（必须 0） / 不该动的形状被动的行数 = %d（必须 0）'
          % (ms_bad, nq_bad, hi_bad))
    print('  RESULT: ' + ('PASS' if (ms_bad == 0 and hi_bad == 0 and nq_bad == 0) else 'FAIL'))


if __name__ == '__main__':
    main()
