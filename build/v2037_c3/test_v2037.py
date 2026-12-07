# -*- coding: utf-8 -*-
"""[v2037] c3 专项 40 线程真同步门禁（复用 build/v2032_csr_sortpool/test_csr40.py 的 compose/DRV）。

为什么新建：① `test_csr40.py` 把 PKG 写死成 v2032-csr-sortpool；② 它的排序族桩是 v1932 的
**3 参** `MrgSort`，而 v2032b / v2037 的 kernel 用的是真机那版 **6 参**（`elementLengths`+`sortedNum`）
⇒ 直接对 v2037 编译不过。本脚本 import 它、换 PKG、把桩升级成 6 参 + 4 参 ctor，其余逐字复用。

用法：python -X utf8 -B build/v2037_c3/test_v2037.py [--pkgs v2037-c3-fast,v2032b-csr-sortpool-fix]
"""
import io
import importlib.util
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BASE = os.path.join(ROOT, 'build', 'v2032_csr_sortpool', 'test_csr40.py')

OLD_STRUCT = '''template <typename T>
struct MrgSortSrcList {
    LocalTensor<T> src0;
    LocalTensor<T> src1;
    LocalTensor<T> src2;
    LocalTensor<T> src3;
};'''

NEW_STRUCT = '''template <typename T>
struct MrgSortSrcList {
    LocalTensor<T> src0;
    LocalTensor<T> src1;
    LocalTensor<T> src2;
    LocalTensor<T> src3;
    MrgSortSrcList() {}
    MrgSortSrcList(const LocalTensor<T> &a, const LocalTensor<T> &b,
                   const LocalTensor<T> &c, const LocalTensor<T> &d)
        : src0(a), src1(b), src2(c), src3(d) {}
};

// [v2037] 真机 6 参形态：`MrgSort<T,false>(dst, srcList, elementLengths, sortedNum, validBit, repeatTimes)`
template <typename T, bool stable = true>
inline void MrgSort(const LocalTensor<T> &dst, const MrgSortSrcList<T> &srcList,
                    const uint16_t elementLengths[4], uint32_t sortedNum[4],
                    uint16_t validBit, uint16_t repeatTimes) {
    ++g_n_vec; ++g_n_mrgsort;
    (void)stable;
    const LocalTensor<T> *sl[4] = {&srcList.src0, &srcList.src1, &srcList.src2, &srcList.src3};
    if ((ShimUbOff(dst) % 32) != 0) { ShimViol("MrgSort.dstAlign32", ShimUbOff(dst), 32); return; }
    if (validBit != 3 && validBit != 7 && validBit != 15) {
        ShimViol("MrgSort.validBit", validBit, 15); return;
    }
    if (repeatTimes != 1) { ShimViol("MrgSort.repeatTimes!=1", repeatTimes, 1); return; }
    const long long a0 = ShimUbOff(dst);
    long long tot = 0;
    int32_t cur[4] = {0, 0, 0, 0};
    for (int32_t k = 0; k < 4; ++k) {
        sortedNum[k] = elementLengths[k];
        if (!((validBit >> k) & 1)) { continue; }
        if (elementLengths[k] > 4095) { ShimViol("MrgSort.len4095", elementLengths[k], 4095); return; }
        const long long b0 = ShimUbOff(*sl[k]);
        if ((b0 % 8) != 0) { ShimViol("MrgSort.srcAlign8", b0, 8); return; }
        const long long b1 = b0 + 8 * (long long)elementLengths[k];
        const long long a1 = a0 + 8 * (long long)(tot + elementLengths[k]);
        if (!(a1 <= b0 || b1 <= a0)) { ShimViol("MrgSort.overlap", a0, b0); return; }
        tot += elementLengths[k];
    }
    for (long long s = 0; s < tot; ++s) {
        int32_t bk = -1;
        for (int32_t k = 0; k < 4; ++k) {
            if (!((validBit >> k) & 1)) { continue; }
            if (cur[k] >= (int32_t)elementLengths[k]) { continue; }
            if (bk < 0) { bk = k; continue; }
            const float a = sl[k]->p[2 * cur[k]];
            const float b = sl[bk]->p[2 * cur[bk]];
            if (a > b) { bk = k; }
        }
        if (bk < 0) { break; }
        const int32_t e = cur[bk]++;
        dst.p[2 * s]     = sl[bk]->p[2 * e];
        std::memcpy(&dst.p[2 * s + 1], &sl[bk]->p[2 * e + 1], 4u);
    }
}'''

# ---- DRV 里加"标量访问计数"（g_n_get/set/vec/bar 逐线程汇总）----
P_ARR = 'std::vector<long long> sortv(40, 0), mrgsv(40, 0), violv(40, 0);'
P_ARR_NEW = ('std::vector<long long> sortv(40, 0), mrgsv(40, 0), violv(40, 0),\n'
             '                         getv(40, 0), setv(40, 0), vecv(40, 0), barv(40, 0);')
P_HAR = 'violv[t] = (long long)g_viol;'
P_HAR_NEW = ('violv[t] = (long long)g_viol;\n'
             '                getv[t] = (long long)g_n_get; setv[t] = (long long)g_n_set;\n'
             '                vecv[t] = (long long)g_n_vec; barv[t] = (long long)g_n_bar;')
P_SUM = 'sortsum += sortv[t]; mrgsum += mrgsv[t]; violsum += violv[t];'
P_SUM_NEW = ('sortsum += sortv[t]; mrgsum += mrgsv[t]; violsum += violv[t];\n'
             '        getsum += getv[t]; setsum += setv[t]; vecsum += vecv[t]; barsum += barv[t];')
P_DECL = 'long long sortsum = 0, mrgsum = 0, violsum = 0;'
P_DECL_NEW = ('long long sortsum = 0, mrgsum = 0, violsum = 0;\n'
              '    long long getsum = 0, setsum = 0, vecsum = 0, barsum = 0;')
P_PRT = '''                " sort32=%lld mrgsort=%lld viol=%lld\\n",
                nok, (long long)nqsum, (long long)unw0, (long long)unw1,
                sortsum, mrgsum, violsum);'''
P_PRT_NEW = '''                " sort32=%lld mrgsort=%lld viol=%lld"
                " get=%lld set=%lld vec=%lld bar=%lld\\n",
                nok, (long long)nqsum, (long long)unw0, (long long)unw1,
                sortsum, mrgsum, violsum, getsum, setsum, vecsum, barsum);'''


def load_base():
    spec = importlib.util.spec_from_file_location('tc40_base', BASE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if OLD_STRUCT not in mod.SORT_STUB:
        raise SystemExit('排序族桩的 MrgSortSrcList 形态变了 ⇒ 本脚本要更新')
    mod.SORT_STUB = mod.SORT_STUB.replace(OLD_STRUCT, NEW_STRUCT)
    for pat, new in ((P_ARR, P_ARR_NEW), (P_HAR, P_HAR_NEW), (P_SUM, P_SUM_NEW),
                     (P_DECL, P_DECL_NEW), (P_PRT, P_PRT_NEW)):
        if pat not in mod.DRV:
            raise SystemExit('DRV 打补丁失败（形态变了）：%r' % pat[:40])
        mod.DRV = mod.DRV.replace(pat, new)
    return mod


def build(mod, pkg):
    mod.PKG = pkg
    mod.KERNEL = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    outd = os.path.join(HERE, '_t_' + pkg.split('-')[0])
    if not os.path.isdir(outd):
        os.makedirs(outd)
    mod.OUTD = outd
    print('  ---- 编译 %s ----' % pkg)
    a = mod.compose(False, 'A')
    b = mod.compose(True, 'B')
    return a, b, outd


# c3 判题画像：fp16 / D=2 / !seg / bn=40；r 按 h≈37 反解（r = sqrt(h/(pi*n))）
#   注意：test_csr40 的 DRV 造的是 [-1,1]^2 均匀点 ⇒ 期望命中数 = n*pi*r^2/4。
HITS = 37


def cases():
    out = []
    for n in (16384, 20000, 24576):
        r = math.sqrt(4.0 * HITS / (math.pi * n))
        for m in (256, 512, 1024, 1500):
            for k in (64, 72, 100, 128):
                out.append(('c3-n%d-m%d-k%d' % (n, m, k), n, m, 2, k, r, 1, 0, 0))
    return out


def ladder():
    """密度阶梯（判题 c3 形状固定）：验证代价门在**过低命中数**时自动拒绝排池（不付税）。"""
    out = []
    for r in (0.002, 0.010, 0.020, 0.030, 0.045, 0.0536, 0.070, 0.100, 0.200, 0.400, 1.000):
        h = 16384 * math.pi * r * r / 4.0
        out.append(('h%05.1f-r%.4f' % (h, r), 16384, 1500, 2, 64, r, 1, 0, 0))
    return out


RE = re.compile(r'CSR ok=(\d+) nqsum=(\d+) unwritten0=(\d+) unwritten1=(\d+)'
                r' sort32=(\d+) mrgsort=(\d+) viol=(\d+)(?: get=(\d+) set=(\d+) vec=(\d+) bar=(\d+))?')


def csr_expect(n, m, d, k, r):
    """逐字复刻 RadiusGlobalCSR 的入场门 + scratch 预算门 ⇒ 40 核是否 **应该** 全进。"""
    if d not in (2, 3):
        return 0
    if n < 4096 or m < 1024 or m > 131072:
        return 0
    if n > 16777216 or k < 32 or (k & 7) != 0 or k > 2048:
        return 0
    if not (r > 0.0):
        return 0
    if r >= 1.0:
        return 0        # r >= span/2（本驱动 span≈2）⇒ gn<=2 退化网格 ⇒ #1b 后一致回退
    C = 1024 if d == 2 else 1000
    histB = 40 * C * 4
    pStep = (4 * n + 31) & ~31
    qStep = (4 * m + 31) & ~31
    o = 40 * 8 * 4
    o += histB * 2                     # ph + qh
    o += pStep * 3 + (pStep if d == 3 else 0)
    o += qStep * 4 + (qStep if d == 3 else 0)
    if o + 32 > m * k * 8:
        return 0
    return 40


def run(exe, fo, args):
    try:
        p = subprocess.run([exe, fo] + args, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=1200)
    except subprocess.TimeoutExpired:
        return None, 'TIMEOUT'
    if p.returncode != 0:
        return None, 'exit=%d %s' % (p.returncode, (p.stderr or '')[:200])
    return (p.stdout or '').strip(), None


def main():
    pkgs = ['v2037-c3-fast', 'v2032b-csr-sortpool-fix']
    if '--pkgs' in sys.argv:
        pkgs = sys.argv[sys.argv.index('--pkgs') + 1].split(',')
    mod = load_base()
    exes = {}
    for pkg in pkgs:
        exes[pkg] = build(mod, pkg)
    print()
    bad = 0
    gold = {}      # (n,m,k) -> 标量链字节
    total = 0
    cl = ladder() if '--density' in sys.argv else cases()
    if '--limit' in sys.argv:
        cl = cl[:int(sys.argv[sys.argv.index('--limit') + 1])]
    for (name, n, m, d, k, r, f16, ign, same) in cl:
        args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
                '%d' % f16, '%d' % ign, '%d' % same, '0', '0']
        key = (n, m, k, r)          # r 必须进 key：密度阶梯同 (n,m,k) 不同 r
        row = ['  %-20s' % name]
        for pkg in pkgs:
            exeA, exeB, outd = exes[pkg]
            fa = os.path.join(outd, '_%s_A.bin' % name)
            fb = os.path.join(outd, '_%s_B.bin' % name)
            if key not in gold:
                out, err = run(exeA, fa, args)
                if err:
                    print('  %-20s [%s] A 列失败 %s' % (name, pkg, err))
                    bad += 1
                    continue
                gold[key] = open(fa, 'rb').read()
            out, err = run(exeB, fb, args)
            total += 1
            if err:
                print('  %-20s [%s] B 列失败 %s' % (name, pkg, err))
                bad += 1
                continue
            mb = RE.search(out)
            if mb is None:
                print('  %-20s [%s] 汇总行解析失败：%s' % (name, pkg, out[:120]))
                bad += 1
                continue
            bb = open(fb, 'rb').read()
            eq = (bb == gold[key])
            nok = int(mb.group(1)); nqsum = int(mb.group(2))
            unw0 = int(mb.group(3)); unw1 = int(mb.group(4))
            nsrt = int(mb.group(5)); nmrg = int(mb.group(6)); nviol = int(mb.group(7))
            getv = int(mb.group(8) or 0); setv = int(mb.group(9) or 0)
            vecv = int(mb.group(10) or 0); barv = int(mb.group(11) or 0)
            expect = csr_expect(n, m, d, k, r)
            ok = (eq and nok == expect and nqsum == m and unw0 == 0 and unw1 == 0
                  and nviol == 0 and nmrg == 3 * nsrt)
            if not ok:
                bad += 1
            row.append('[%s %s ok=%d/%d srt=%d get=%d set=%d vec=%d]'
                       % (pkg.split('-')[0], 'A==B' if eq else 'A!=B', nok, expect,
                          nsrt, getv, setv, vecv))
        print('  '.join(row))
    print()
    print('执行 %d 次 B 列；失败 %d' % (total, bad))
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
