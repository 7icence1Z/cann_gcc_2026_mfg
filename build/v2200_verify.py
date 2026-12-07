# -*- coding: utf-8 -*-
"""[v2200] c5 排序臂的 `bn=40` 判题拓扑门禁（**新建脚本**，不改任何既有脚本）。

为什么另建：`build/_suite_vec.py`（常设门禁）跑的是 `bn=1`，而 `RadiusGlobalCSR` 在
`L4007  if (a.seg || a.bn != 40) { return false; }` 上直接把 bn=1 挡在外面 ⇒ **对新臂零覆盖**
（AGENTS §9 第 20 条）。既有的 `bn=40` 门在 `build/v2045_csrv4/test_csrv4.py`，本脚本**复用它的
40 线程宿主栅栏 + 拟合 shim 的拼装器**（import 后改它的 `KERNEL/OUTD/PKG` 全局再过一遍），只做四件事：

  ① 给 `build/research/2dtile/shim2dt.h` 拼上 v1932 的**真语义**排序桩（`Sort32` / `MrgSort` 族）
     ⇒ 否则 `Sort32` 没声明，B 列连编译都过不去（**这也是常设门禁对 v2192 基线本身的盲点**）；
  ② 加两条本包专属探针（17 = 本核真走排序臂，18 = 本核游程数）并让驱动打印 `arm/sprun`；
  ③ 三列并跑：A=本包标量链（bn=1，golden）、B=**本包** `bn=40`、C=**父包 v2192** `bn=40`；
     判据 `A==B` **且** `B==C`（后者才是"与 v2192 逐字节相同"的直接证据，A==B 只证明"与标量链同"）；
  ④ 形状矩阵：判题 c5 族（长 × m × k × 密度）+ 门边界（`npM` 刚好 64 / 刚好越容量）+ 非 c5 对照。

用法：python -X utf8 -B build\\v2200_verify.py [-v]
"""
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


T45 = os.path.join(ROOT, 'build', 'v2045_csrv4', 'test_csrv4.py')
t45 = load(T45, 't45')

PKG = 'v2200-c5-sortcsr'
BASE = 'v2192-ms-tail3del'
NEWK = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OLDK = os.path.join(ROOT, 'ops', 'radius', BASE, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, 'v2200_sortcsr')
os.makedirs(OUTD, exist_ok=True)
t45.OUTD = OUTD
t45.PKG = PKG

# ===================== ① 探针：给 17/18 号开独立计数器 =====================
_o17 = 'inline void RadiusProbeHook(int id, int v) {\n'
_n17 = ('static long long g_p17 = 0;   // [v2200] 排序臂真执行的核数\n'
        'static long long g_p19 = 0;   // [v2200] 排序臂写出的游程总数\n'
        'inline void RadiusProbeHook(int id, int v) {\n'
        '    if (id == 17) { __sync_fetch_and_add(&g_p17, (long long)v); return; }\n'
        '    if (id == 18) { __sync_fetch_and_add(&g_p19, (long long)v); return; }\n')
if t45.SORT_STUB.count(_o17) != 1:
    raise SystemExit('PROBE_STUB 锚点命中 %d 次（要求 1）' % t45.SORT_STUB.count(_o17))
t45.SORT_STUB = t45.SORT_STUB.replace(_o17, _n17, 1)

# ===================== ② 驱动：把这两个计数器打出来 =====================
_a = '" sort32=%lld mrgsort=%lld viol=%lld\\n",'
_b = 'sortsum, mrgsum, violsum);'
if t45.DRV.count(_a) != 1 or t45.DRV.count(_b) != 1:
    raise SystemExit('DRV 锚点命中数不对: %d / %d' % (t45.DRV.count(_a), t45.DRV.count(_b)))
t45.DRV = t45.DRV.replace(_a, '" sort32=%lld mrgsort=%lld viol=%lld arm=%lld sprun=%lld\\n",', 1)
t45.DRV = t45.DRV.replace(_b, 'sortsum, mrgsum, violsum, g_p17, g_p19);', 1)

# ===================== ②b shim 补 `HardEvent` 枚举（**新建副本**；不动 build/research/2dtile/shim2dt.h）=====
#   本机 `shim2dt.h` 的 `enum class HardEvent` 只有 9 个成员，缺 `MTE2_S`（内核 L3070 用它等
#   fp16 直连路的 `DataCopyPad` 落定）。真机头文件里有 ⇒ 这是**桩的缺口**，不是内核的问题。
#   只在 build/v2200_sortcsr/ 下生成一份补过的副本，供本脚本三列共用（`ab.SHIM` 是 t45.compose 现读的）。
_srcshim = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
_txt = io.open(_srcshim, encoding='utf-8').read()
_me = re.search(r'enum class HardEvent \{([^}]*)\};', _txt)
if _me is None:
    raise SystemExit('shim 里找不到 HardEvent 枚举')
_have = {x.strip().split('=')[0].strip() for x in _me.group(1).split(',') if x.strip()}
_used = set()
for _k in (NEWK, OLDK):
    _used |= set(re.findall(r'HardEvent::(\w+)', io.open(_k, encoding='utf-8').read()))
_miss = sorted(_used - _have)
if _miss:
    _add = ''.join(', %s = %d' % (nm, 100 + i) for i, nm in enumerate(_miss))
    _txt = _txt[:_me.end(1)] + _add + _txt[_me.end(1):]
_shim2 = os.path.join(OUTD, 'shim_v2200.h')
with io.open(_shim2, 'w', encoding='utf-8', newline='\n') as f:
    f.write(_txt)
t45.ab.SHIM = _shim2
print('  桩补丁：HardEvent 缺 %s（已在新副本里补齐，原 shim 未动）' % (_miss if _miss else '无'))

# ===================== ③ 三列编译 =====================
t45.KERNEL = NEWK
exeA = t45.compose(False, 'A_v2200')     # 标量链 golden（bn=1 全量）
exeB = t45.compose(True, 'B_v2200')      # 本包 bn=40
t45.KERNEL = OLDK
exeC = t45.compose(True, 'C_v2192')      # 父包 bn=40（逐字节对拍的直接对象）

# ===================== ④ 形状矩阵 =====================
#   tuple = (name, n, m, d, k, r, f16, ign, same, hot, csr_hit)
#   `want` = 期望本核排序臂是否开：1 = 40/40 核都要真跑；0 = 40/40 一律不开；None = 不判（只记录）
MY = [
    # ---- 父包自己先否决的形状（本臂根本到不了；仍要证 A==B==C 的 fallback 等价）----
    ('v2200-off-n1024',        1024,   256, 3, 32, 0.10, 1, 0, 0, 0, 0),   # 父包 `n>=4096` / `m>=512` 先否决
    ('v2200-off-n2560',        2560,   512, 3, 64, 0.10, 1, 0, 0, 0, 0),   # 同上（n<4096）
    ('v2200-off-n8192-k32',    8192,  1024, 3, 32, 0.10, 1, 0, 0, 0, 0),   # 父包容量式在 k=32 档不接
    # ---- 判题 c5 族（blockDim=40、每核 npt = n/40）----
    ('v2200-c5-n8192-m1024',   8192,  1024, 3, 64, 0.10, 1, 0, 0, 0, 1),   # npM=205
    ('v2200-c5-n8192-ign',     8192,  1024, 3, 64, 0.20, 1, 1, 1, 0, 1),   # 同集 + ignore_same_index
    ('v2200-c5-n32768-m2048', 32768,  2048, 3, 64, 0.10, 1, 0, 0, 0, 1),   # npM=820
    ('v2200-c5-n57344-m5120', 57344,  5120, 3, 64, 0.10, 1, 0, 0, 0, 1),   # 判题 c5 下沿 + m 大
    ('v2200-c5-n61440-m4096', 61440,  4096, 3, 64, 0.10, 1, 1, 1, 0, 1),   # 判题 c5 中值（同集+ign）
    ('v2200-c5-n65536-m5120', 65536,  5120, 3, 64, 0.10, 1, 0, 0, 0, 1),   # 判题 c5 上沿
    ('v2200-c5-n65536-dense', 65536,  4096, 3, 64, 0.40, 1, 0, 0, 0, 1),   # 稠密：单格塞满 ⇒ 游程少
    ('v2200-c5-n65536-hot',   65536,  4096, 3, 64, 0.10, 1, 0, 0, 1, 1),   # 超挤格（hot）
    ('v2200-c5-n65536-r0',    65536,  1024, 3, 64, 0.00, 1, 0, 0, 0, 0),   # r=0 ⇒ 入门前就回退
    # ---- 门边界：`nptR <= nmax-1(1727)` 的开合，只差 1 个点 ----
    ('v2200-bnd-on-n67840',   67840,  4096, 3, 64, 0.10, 1, 0, 0, 0, 1),   # npM=1696 ⇒ nptR=1696 开
    ('v2200-bnd-off-n67841', 67841,  4096, 3, 64, 0.10, 1, 0, 0, 0, 1),   # npM=1697 ⇒ 1728 关
    ('v2200-bnd-off-n69120', 69120,  4096, 3, 64, 0.10, 1, 0, 0, 0, 1),   # npM=1728 ⇒ 1728 关
    # ---- 非 c5 对照（同一份内核，臂必须闭嘴）----
    ('v2200-ctrl-d3-fp32',   61440,  4096, 3, 64, 0.10, 0, 0, 0, 0, 1),   # DD=3 但 fp32
    ('v2200-ctrl-d2-f16',    61440,  4096, 2, 64, 0.10, 1, 0, 0, 0, 1),   # fp16 但 DD=2（c3 族）
]
CASES = list(t45.CASES) + [c for c in MY if c[0] not in {x[0] for x in t45.CASES}]

WANT = {c[0]: None for c in CASES}
# 显式登记（不靠推断，避免"门到底开没开"变成事后叙事）
for name in ('v2200-off-n1024', 'v2200-off-n2560', 'v2200-off-n8192-k32',
             'v2200-bnd-off-n67841', 'v2200-bnd-off-n69120',
             'v2200-ctrl-d3-fp32', 'v2200-ctrl-d2-f16', 'v2200-c5-n65536-r0'):
    WANT[name] = 0
for name in ('v2200-c5-n8192-m1024', 'v2200-c5-n8192-ign', 'v2200-c5-n32768-m2048',
             'v2200-c5-n57344-m5120', 'v2200-c5-n61440-m4096', 'v2200-c5-n65536-m5120',
             'v2200-c5-n65536-dense', 'v2200-c5-n65536-hot', 'v2200-bnd-on-n67840',
             'c5real-d3-f16-n61k', 'c5real-d3-f16-n61k-ign', 'c5real-d3-f16-r30'):
    WANT[name] = 1

SUMRE = re.compile(r'ok=(\d+) nqsum=(\d+) unwritten0=(\d+) unwritten1=(\d+)'
                   r' sort32=(\d+) mrgsort=(\d+) viol=(\d+)')
ARMRE = re.compile(r'arm=(\d+) sprun=(\d+)')


def run(exe, args, out):
    try:
        p = subprocess.run([exe, out] + args, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=1800)
    except subprocess.TimeoutExpired:
        return None, 'TIMEOUT（栅栏没对齐 ⇒ 死锁）'
    if p.returncode != 0:
        return None, 'exit=%d %s' % (p.returncode, (p.stderr or '')[:200])
    return (p.stdout or ''), None


def main():
    verbose = '-v' in sys.argv
    print('== [v2200] bn=40 判题拓扑门禁：%d 个用例 × 3 列（A 标量 / B 本包 / C 父包 v2192）==' % len(CASES))
    bad = 0
    arm_seen = {}
    for (name, n, m, d, k, r, f16, ign, same, hot, hit) in CASES:
        args = ['%d' % n, '%d' % m, '%d' % d, '%d' % k, '%.6f' % r,
                '%d' % f16, '%d' % ign, '%d' % same, '%d' % hot]
        fo = [os.path.join(OUTD, '_%s_%s.bin' % (name, t)) for t in ('A', 'B', 'C')]
        blobs, notes, err = [], [], None
        for exe, f in ((exeA, fo[0]), (exeB, fo[1]), (exeC, fo[2])):
            so, e = run(exe, args, f)
            if e is not None:
                err = e
                break
            notes.append((so or '').strip().replace('\n', ' | '))
            with open(f, 'rb') as fp:
                blobs.append(fp.read())
        if err is not None:
            print('  %-26s  %s' % (name, err))
            bad += 1
            continue
        eq_ab = (blobs[0] == blobs[1])
        eq_bc = (blobs[1] == blobs[2])
        mb = SUMRE.search(notes[1])
        ma = ARMRE.search(notes[1])
        mc = ARMRE.search(notes[2])
        if mb is None or ma is None or mc is None:
            print('  %-26s  汇总行解析失败：%s' % (name, notes[1][:140]))
            bad += 1
            continue
        nok, nqsum = int(mb.group(1)), int(mb.group(2))
        unw0, unw1 = int(mb.group(3)), int(mb.group(4))
        nsrt, nmrg, nviol = int(mb.group(5)), int(mb.group(6)), int(mb.group(7))
        arm, sprun = int(ma.group(1)), int(ma.group(2))
        arm_old = int(mc.group(1))
        arm_seen[name] = (arm, sprun, nsrt, nmrg)
        ok_hit = (nok == 40) if hit == 1 else ((nok == 0) if hit == 0 else (nok in (0, 40)))
        ok_nq = (nqsum == m)
        ok_unw = (unw0 == 0 and unw1 == 0)
        ok_viol = (nviol == 0) and (arm_old == 0)     # C 列不该有本包的探针计数
        want = WANT.get(name)
        if want == 1:
            ok_arm = (arm == 40 and sprun >= 40 and nsrt > 0 and nok == 40)
        elif want == 0:
            ok_arm = (arm == 0)
        else:
            ok_arm = (arm in (0, 40))
        verdict = eq_ab and eq_bc and ok_hit and ok_nq and ok_unw and ok_viol and ok_arm
        if not verdict:
            bad += 1
        print('  %-26s n=%-6d m=%-5d d=%d k=%-3d r=%-4.2f f16=%d  A==B:%-5s B==C:%-5s '
              'ok=%d/40 nq=%d/%d unw=%d/%d sort32=%d mrg=%d viol=%d arm=%d/40 runs=%d  %s'
              % (name, n, m, d, k, r, f16, str(eq_ab), str(eq_bc), nok, nqsum, m,
                 unw0, unw1, nsrt, nmrg, nviol, arm, sprun,
                 'PASS' if verdict else 'FAIL'))
        if verbose or not verdict:
            print('      want_arm=%s  %s' % (want, notes[1][:220]))
    fired = [k for k, v in arm_seen.items() if v[0] == 40]
    print('')
    print('  排序臂执行证据：%d/%d 个用例里 40/40 核真进排序臂' % (len(fired), len(CASES)))
    print('RESULT: %s   (%d/%d 用例不通过)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
