# -*- coding: utf-8 -*-
"""v2290 专用语义门禁：与 build/_suite_vec.py 同口径，但**修掉共享 shim 的两个既有缺口**。

为什么另建（不改冻结文件）：
  `build/research/2dtile/shim2dt.h` 里
    ① `enum class HardEvent` 没有 `MTE2_S`（父包 `#ifdef RADIUS_HAVE_VEC` 段用了它）；
    ② 没有 `Sort32` / `MrgSortSrcList` / `MrgSort`（父包 L3583 起的"格首排池"臂用了它们）。
  这两处都在 `#ifdef RADIUS_HAVE_VEC` 里 ⇒ **B 列编不过**，而且**冻结父包 `v2278-c6-rowdirect`
  同样编不过**（已实测）⇒ 是该本基点的既有基础设施缺口，不是任何臂引入的。
  本脚本只把 shim 读进内存、打补丁后合成 TU，**不落盘改任何既有文件**；新增文件只有本 .py 与 `_suite/` 下的产物。

判据（与原门禁一致）：29 个用例 A 列（标量链）与 B 列（`RADIUS_HAVE_VEC`）落盘逐字节相同。
补的 `Sort32`/`MrgSort` 是 **abort 桩**：一旦那些向量臂真被调用，进程会以非 0 退出 ⇒ 看得见，
不会静默给出"假 PASS"。

用法：python -B build\v2289_gate.py [包名] [-v] [--only 用例名子串]
"""
import ast
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
SUITE = os.path.join(HERE, '_suite_vec.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
VERBOSE = '-v' in sys.argv
PKG = argv[0] if argv else 'v2290-c6xst-cap4k'
ONLY = None
for i, a in enumerate(sys.argv[1:]):
    if a == '--only':
        ONLY = sys.argv[i + 2]
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_suite')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# ---- 从 _suite_vec.py 源码里搬 CASES（不 import，避免它自己跑起来）----
_src = io.open(SUITE, encoding='utf-8').read()
i0 = _src.index('CASES = [') + len('CASES = ')
_lines = [l.split('#')[0] for l in _src[i0:].split('\n')]
_body = '\n'.join(_lines)
_depth = 0
for _k, _ch in enumerate(_body):
    if _ch == '[':
        _depth += 1
    elif _ch == ']':
        _depth -= 1
        if _depth == 0:
            break
CASES = ast.literal_eval(_body[:_k + 1])
assert len(CASES) == 29, len(CASES)

STUB = '''
namespace AscendC {
template <typename... R> inline void Sort32(R&&...) { std::abort(); }
template <typename T> struct MrgSortSrcList {
    template <typename... R> explicit MrgSortSrcList(R&&...) {}
};
template <typename T, bool B = false, typename... R> inline void MrgSort(R&&...) { std::abort(); }
// v2289 单趟窗测试用到 Abs（真机 API 存在，见 refs/others/code/op_kernel/pinv_compact.h L159）
template <typename T>
inline void Abs(LocalTensor<T> dst, const LocalTensor<T> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) {
        const T v = src.GetValue(i);
        dst.SetValue(i, v < (T)0 ? (T)(-v) : v);
    }
}
// 消歧义：shim 并存 by-value / const-ref 两个 DataCopy 模板 ⇒ 给 int32 UB->UB 一个非模板重载
inline void DataCopy(LocalTensor<int32_t> dst, const LocalTensor<int32_t> &src, uint32_t count) {
    for (uint32_t i = 0; i < count; ++i) { dst.SetValue(i, src.GetValue(i)); }
}
}
'''


def patched_shim():
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    assert 'Sort32' not in shim and 'MTE2_S' not in shim
    m = re.search(r'enum class HardEvent \{[^}]*\}', shim)
    assert m, 'shim 的 HardEvent 找不到'
    new = m.group(0)[:-1].rstrip() + ', MTE2_S = 9, S_MTE2 = 10 }'
    shim = shim.replace(m.group(0), new, 1)
    assert 'MTE2_S = 9' in shim
    return shim + '\n#include <cstdlib>\n' + STUB


def compose(vec, tag):
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/v2290_gate.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        patched_shim(),
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:8]) + '\n')
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


def main():
    print('== v2290 门禁（shim 打补丁后）%s   (%d 用例 × 2 列) ==' % (PKG, len(CASES)))
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        if ONLY and ONLY not in name:
            continue
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        # [v2290] probe=1 镜像判题机：SetTiling L6085 判 `probe = !gate322`，而 gate322 要求
        #   `bx>1 || by>1` ⇒ 本门 29 例全是 !seg（bx=by=1）⇒ 真机上 probe 恒 1。
        #   旧版这里传 0 ⇒ 臂的 `if (a.probe) return false;` 死门在门禁里永远碰不到。
        rA, eA = ab.run(exA, c, oA, 1, 0, 1, 0)
        rB, eB = ab.run(exB, c, oB, 1, 0, 1, 0)
        if rA is None or rB is None:
            print('  %-22s 运行失败 A=%s B=%s' % (name, eA, eB))
            bad += 1
            continue
        okb = (rA == rB)
        tag = ''
        if not okb:
            lim = min(len(rA), len(rB))
            p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
            tag = '  首个差异 @ offset %d' % p
            bad += 1
        elif VERBOSE:
            tag = '  字节=%d' % len(rA)
        print('  %-22s A==B: %-5s%s' % (name, okb, tag))
    print('')
    print('RESULT: %s   (%d 不一致)' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


sys.exit(main())
