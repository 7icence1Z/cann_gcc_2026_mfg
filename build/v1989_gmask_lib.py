# -*- coding: utf-8 -*-
"""v1989-gmask-all8 本地专项门禁的公共底盘（**只用于本包的专项脚本**，不是常设门禁）。

为什么需要它（两条盲点，写进 NOTES.md）：

1. `build/research/2dtile/drv.cpp`（冻结）里写死 `RadiusRunRange<DD, FP16>(a)` —— 第三模板参数
   `SMALL_US` 取默认 `false` ⇒ 常设五门**一次都进不了 `RadiusSmallDirect`**（c1/c7 的主路）。
2. 同一个驱动**不注入** `a.bn / a.bid`（`RadiusCoreArgs` 默认 0/0）⇒ `RadiusUbDirect`（c6 主路）
   的分区闸 `if (bn_u <= 0 || bid_u < 0 || bid_u >= bn_u) return false;` 恒不过 ⇒
   **常设五门一次都进不了 `RadiusUbDirect`**。真实内核在 `Process()` 里用
   `GetBlockNum()/GetBlockIdx()` 填这两个字段 —— 驱动的 `bn`/循环变量 `bid` 与它们同义，
   所以注入是**忠实映射**，不是改语义。

做法：不改冻结文件，在 `build/v1989_arms/` 里生成一份带 `mode` 开关的驱动副本（第 8 个参数）：
    mode bit0 = 强制 `SMALL_US = true`
    mode bit1 = 注入 `a.bn = bn; a.bid = bid;`
另外 `compose()` 只接受"包名 + A/B 列"，A 列 = 无 `RADIUS_HAVE_VEC`（标量链），B 列 = 向量臂。
"""
import importlib.util
import io
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB_PATH = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
ARMS_DIR = os.path.join(HERE, 'v1989_arms')
DRV_ARMS = os.path.join(ARMS_DIR, 'drv_arms.cpp')
OUTD = os.path.join(HERE, 'research', '2dtile', '_suite')

_spec = importlib.util.spec_from_file_location('ab2dt', AB_PATH)
ab = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ab)

os.makedirs(ARMS_DIR, exist_ok=True)
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

RE_ST2 = re.compile(r'ST2 gath=(-?\d+).*?bar=(-?\d+)')
RE_ST3 = re.compile(r'ST3 cmp=(-?\d+) gmsk=(-?\d+)')


def make_drv():
    """冻结的 drv.cpp → 带 `mode` 开关的副本（三处改动，其余逐字不变）。"""
    with io.open(ab.DRV, encoding='utf-8', errors='replace', newline='') as f:
        s = f.read().replace('\r\n', '\n')
    assert 'RadiusRunRange<DD, FP16>(a);' in s, 'drv.cpp 形态变了，请重看 v1989_gmask_lib.py'
    s = s.replace('static int g_fail = 0;',
                  'static int g_fail = 0;\n'
                  'static int64_t g_mode = 0;   // 第 8 个参数：bit0=强制 SMALL_US，bit1=注入 bn/bid')
    s = s.replace('int64_t bhead = (argc > 7) ? atoll(argv[7]) : 0;',
                  'int64_t bhead = (argc > 7) ? atoll(argv[7]) : 0;\n'
                  '    g_mode = (argc > 8) ? atoll(argv[8]) : 0;')
    s = s.replace('        a.o1 = o0 + E;\n',
                  '        a.o1 = o0 + E;\n'
                  '        if ((g_mode & 2) != 0) { a.bn = bn; a.bid = bid; }   // Process() 的忠实映射\n')
    s = s.replace('RadiusRunRange<DD, FP16>(a);',
                  'if ((g_mode & 1) != 0) { RadiusRunRange<DD, FP16, true>(a); }\n'
                  '        else                  { RadiusRunRange<DD, FP16, false>(a); }')
    for k in ('g_mode', 'a.bn = bn'):
        assert k in s, k
    assert 'RadiusRunRange<DD, FP16>(a);' not in s
    with io.open(DRV_ARMS, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    return DRV_ARMS


def compose(pkg, vec, tag, land=False):
    """把一个包的 kernel 编成 exe；vec=False ⇒ A 列（标量链，无 RADIUS_HAVE_VEC）。"""
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV_ARMS, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/v1989_gmask_lib.py） %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（无 RADIUS_HAVE_VEC）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tuA_%s_%s.cpp' % (pkg.replace('/', '_').replace('..', 'UP'), tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_A_%s_%s.exe' % (pkg.replace('/', '_').replace('..', 'UP'), tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


def runm(exe, case, out, bn, mode=0):
    """跑一次；返回 (输出字节, stderr)。mode 见模块 docstring。"""
    ab.REF.dump_case(case, ab.CASE)
    p = subprocess.run([exe, ab.CASE, out, '1', str(bn), '0', '0', '0', str(mode)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = (p.stderr or '').strip()
    if p.returncode != 0:
        return None, err
    with io.open(out, 'rb') as f:
        return f.read(), err


def counts(err):
    m2, m3 = RE_ST2.search(err or ''), RE_ST3.search(err or '')
    if not m2 or not m3:
        return None
    return {'gath': int(m2.group(1)), 'bar': int(m2.group(2)),
            'cmp': int(m3.group(1)), 'gmsk': int(m3.group(2))}


def case(name, n, m, d, k, r, dtype='f32', seed_salt=0):
    """按名字派生确定性 seed 的用例（同一名字 ⇒ 同一份数据，跨包可比）。"""
    import zlib
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7 + seed_salt
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dtype, seed=seed,
                        same=False, half=400)
    return c


def main_check(pkg, parent, rows, title):
    """rows: (name, n, m, d, k, r, dtype, mode, [bn...])；逐格 A/B + 父包计数。"""
    make_drv()
    exes = {'A': compose(pkg, False, 'A'), 'B': compose(pkg, True, 'B')}
    if parent:
        exes['PB'] = compose(parent, True, 'B_%s' % pkg)
    print('== %s：%s%s ==' % (title, pkg, ('  vs 父包 %s' % parent) if parent else ''))
    bad = 0
    for (name, n, m, d, k, r, dt, mode, bns) in rows:
        c = case(name, n, m, d, k, r, dt)
        for bn in bns:
            res = {}
            for who in ('A', 'B', 'PB'):
                if who not in exes:
                    continue
                out = os.path.join(OUTD, 'G.%s.%s.bn%d.m%d.%s.txt' % (pkg, name, bn, mode, who))
                raw, err = runm(exes[who], c, out, bn, mode)
                res[who] = (raw, err)
            a, b = res['A'][0], res['B'][0]
            if a is None or b is None:
                print('  %-22s bn=%-3d m%-2d 运行失败: %s'
                      % (name, bn, mode, (res['B'][1] or '')[:140]))
                bad += 1
                continue
            eq = (a == b)
            o = counts(res['B'][1])
            line = '  %-22s bn=%-3d m%-2d A==B:%-5s %s' % (
                name, bn, mode, 'SAME' if eq else 'DIFF',
                (o and 'gath=%-4d gmsk=%-5d cmp=%-5d bar=%-5d'
                 % (o['gath'], o['gmsk'], o['cmp'], o['bar'])) or 'no-stat')
            if parent:
                p = counts(res['PB'][1]) or {}
                dg = p.get('gath', 0) - (o['gath'] if o else 0)
                dk = (o['gmsk'] if o else 0) - p.get('gmsk', 0)
                line += ' | 父 gath=%-4s gmsk=%-5s Δgath=%+d Δgmsk=%+d' % (
                    p.get('gath'), p.get('gmsk'), dg, dk)
                if p and (dg != dk):
                    line += '  <-- ⚠️ Δ 不成对'
                    bad += 1
            print(line)
            if not eq:
                bad += 1
    print('')
    print('RESULT: %s   (%d 处异常)' % ('PASS' if bad == 0 else 'FAIL', bad))
    return bad
