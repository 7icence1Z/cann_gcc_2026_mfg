# -*- coding: utf-8 -*-
"""[v1770-splitkey] `SMALL_US == true`（µs 档：cells 臂被 `if constexpr` 裁掉）的本地对拍。

## 为什么必须有这一道

凭空口的五道门禁（`_suite_vec` / `_suite_cells` / `_suite_seg` / `_golden_cmp` / `v1032_pc`）
**全部通过 1 参/2 参包装以 `SMALL_US = false` 调进内核** ⇒ 它们只证明**默认实例**
（= 父包行为）没变，对 `SMALL_US == true` 那个实例**零覆盖**。
而判题机上 µs 四格（c1/c2/c7/c8）跑的恰恰是 `SMALL_US == true`。

本脚本补这道：同一份 kernel 编**三列**，逐字节对拍。

  REF = 不定义 `RADIUS_HAVE_VEC`            ⇒ 逐查询标量链（出厂路径，被裁臂的等价参照）
  B   = 定义 `RADIUS_HAVE_VEC`，`SMALL_US = false` ⇒ 向量臂 + cells 臂（= 父包行为）
  T   = 定义 `RADIUS_HAVE_VEC`，`SMALL_US = true`  ⇒ 向量臂，cells 臂编译期消失（= µs 档真身）

判据：每个用例 `REF == B == T`（三列逐字节）。
  REF == B 是已设门禁的前提；本脚本额外钉住 B == T。
  ⇒ `T == REF` 同时说明「裁掉 cells 臂」与「标量链」等价，即裁臂没有改变任一用例的输出。

另附一条**体积读数**（不是时间读数）：同一份源码编 `SMALL_US=false / true` 两份 `.o`，
报 `.text` 字节差 ⇒ 「µs 档到底裁掉了多少机器码」。**这是本机 x86 g++ 的数，只作量级参照**，
真机 AICore 的二进制由 CANN 工具链生成，不保证同比例。

## 已知边界（不许当证据用）

* 这是**语义**对拍 + **体积**读数，**不是时间读数**。判题耗时一律 `[UNVERIFIED]`。
* 用例表在运行时从冻结的门禁脚本里**正则抽取**（`_suite_vec.py` / `_suite_cells.py` 的 `CASES`），
  不复制常量 ⇒ 门禁表改了这里自动跟随；抽取失败会直接报错，不会静默跑空集。

用法： python -X utf8 -B build/v1770_splitkey_smallus.py [包名，默认 v1770-splitkey] [bn ...]
"""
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

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1770-splitkey'
BNS = [int(a) for a in argv[1:]] or [1, 40]
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_suite_smallus')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

ROW = re.compile(
    r"\(\s*'([^']+)'\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([0-9.]+)\s*,"
    r"\s*'(\w+)'\s*,\s*(True|False)\s*,\s*(True|False)\s*,\s*(\d+)\s*\)")


def load_cases(path, tag):
    """从冻结门禁脚本里抽出 CASES 表（10 字段元组），逐字使用，不复制常量。"""
    txt = io.open(path, encoding='utf-8').read()
    m = re.search(r'^CASES = \[\n(.*?)^\]', txt, re.S | re.M)
    if not m:
        raise SystemExit('抽不到 CASES：%s' % path)
    rows = ROW.findall(m.group(1))
    if not rows:
        raise SystemExit('CASES 里没有 10 字段行：%s' % path)
    out = [(r[0], int(r[1]), int(r[2]), int(r[3]), int(r[4]), float(r[5]),
            r[6], r[7] == 'True', r[8] == 'True', int(r[9])) for r in rows]
    print('  用例表 %-14s %d 条（来自 %s）' % (tag, len(out), os.path.basename(path)))
    return out


CASES = []
for _p, _t in ((os.path.join(HERE, '_suite_vec.py'), 'vec'),
               (os.path.join(HERE, '_suite_cells.py'), 'cells')):
    CASES += [(a[0],) + a[1:] for a in load_cases(_p, _t)]


def compose(col, tag):
    """col: 'REF' | 'B' | 'T'。T 列只把驱动里的 1 参调用改成 3 参（不动内核、不动冻结脚本）。"""
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    if col == 'T':
        old = '        RadiusRunRange<DD, FP16>(a);'
        if drv.count(old) != 1:
            raise SystemExit('驱动里 1 参调用不是恰好 1 处（%d）⇒ 冻结脚本改过了' % drv.count(old))
        drv = drv.replace(old, '        RadiusRunRange<DD, FP16, true>(a);')
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/v1770_splitkey_smallus.py）  %s  col=%s' % (PKG, col),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if col != 'REF' else '// REF 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, col))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, col))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, col))
    print('  编译 OK: %s_%s.exe' % (PKG, col))
    return exe, tu


def text_bytes(tu):
    """只编 .o，读 .text 段字节数（体积读数，不是时间读数）。"""
    obj = tu.replace('.cpp', '.o')
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-c', '-o', obj, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        return None, '编译失败'
    s = subprocess.run(['size', obj], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if s.returncode != 0:
        return None, 'size 不可用'
    for ln in s.stdout.splitlines()[1:]:
        f = ln.split()
        if len(f) >= 2 and f[0].isdigit():
            return int(f[0]), 'size %s' % os.path.basename(obj)
    return None, 'size 输出解析失败'


def main():
    print('== SMALL_US 对拍：%s   (%d 个用例 × 3 列, bn=%s) =='
          % (PKG, len(CASES), ','.join(str(b) for b in BNS)))
    exREf, tuREf = compose('REF', 'REF')
    exB, tuB = compose('B', 'B')
    exT, tuT = compose('T', 'T')

    print('')
    bad = 0
    for bn in BNS:
        print('-- bn=%d（%s） --' % (bn, '判题拓扑' if bn > 1 else '默认单块'))
        for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
            seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
            _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                                same=same, half=half)
            outs = {}
            fails = ''
            for col, exe in (('REF', exREf), ('B', exB), ('T', exT)):
                o = os.path.join(OUTD, '%s.%s.bn%d.%s.txt' % (PKG, name, bn, col))
                res, err = ab.run(exe, c, o, bn)
                if res is None:
                    fails += ' %s 运行失败(%s)' % (col, err)
                outs[col] = res
            if fails or outs['REF'] is None or outs['B'] is None or outs['T'] is None:
                print('  %-22s bn=%-2d %s' % (name, bn, fails or '空输出'))
                bad += 1
                continue
            ok = (outs['REF'] == outs['B'] == outs['T'])
            note = ''
            if not ok:
                bad += 1
                for a, b in (('REF', 'B'), ('B', 'T')):
                    if outs[a] != outs[b]:
                        lim = min(len(outs[a]), len(outs[b]))
                        p = next((t for t in range(lim) if outs[a][t] != outs[b][t]), lim)
                        note += ' %s!=%s@%d' % (a, b, p)
            print('  %-22s bn=%-2d REF==B==T: %-5s %5d B%s'
                  % (name, bn, ok, len(outs['T']), note))
        print('')

    print('== 体积读数（x86 g++ -O2，只作量级参照，不是时间） ==')
    nB, wB = text_bytes(tuB)
    nT, wT = text_bytes(tuT)
    if nB and nT:
        print('  SMALL_US=false  .text = %8d B   (%s)' % (nB, wB))
        print('  SMALL_US=true   .text = %8d B   (%s)' % (nT, wT))
        print('  ⇒ 裁掉            %8d B (%.2f%%)   ← 只在 µs 档实例里生效'
              % (nB - nT, 100.0 * (nB - nT) / nB if nB else 0.0))
    else:
        print('  体积读数不可用：false=%s / true=%s' % (wB, wT))

    print('')
    print('RESULT: %s   (%d 处不一致 / 共 %d 个用例 × %d 个 bn)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES), len(BNS)))
    return 0 if bad == 0 else 1


sys.exit(main())
