# -*- coding: utf-8 -*-
"""v2111 独立验证脚手架：把**薄路径**（`RadiusSmallDirect` 的 `multiB` 支）编进本地 CPU 桩并对拍。

## 为什么必须另建（不是重复劳动）

`build/_suite_vec.py` / `build/v1032_pc.py` 用的驱动是 `build/research/2dtile/drv.cpp`，
它调 `RadiusRunRange<DD,FP16>(a)`（`SMALL_US` 默认 **false**）⇒ **永远不进 `RadiusSmallDirect`**；
本包的唯一改动就在那个函数里 ⇒ 那两道门对本包是**结构性盲区**（AGENTS §9 ⑳）。
本目录自带 `drv_us4.cpp`（从 `build/v2107_verify/` 整份复制，只加 `rot` 形参与插桩打印）。

## 三条独立证据（本脚本全跑）

1. **A/B 逐位**：同一条用例、同一个进程里 `rot=0`（`multiB` 关 ⇒ `bx>1` 被 fail-closed 打回
   `RadiusRunRange` = 父包在真机上跑的那条 arm）与 `rot=1`（新支）各跑一遍，逐元素比
   ⇒ 证明"新支 == 父包 arm"，**不依赖任何 golden 口径假设**；
2. **golden 对拍**：`tools/radius_ref.py` 的 `wrap-attr-global-scan-beyondclamp` 格
   （= v2024/v2022 两包 8/8 Pass 时用的那一格：窗口 = 全量 n 点、从 `ptr_x[b_eff]` 起环绕、
   `b >= bx` 钳末批、`excl=attr` 走全局号、first-K 按扫描序）；
3. **触发计数**：`-DV2111_PROBE` 下的 `PROBE enter/seg/rotseg/q` + 每核 `mb=`
   ⇒ 证明新支**真的被执行**（不是"旧路自比旧路"）。

## 用法

    from harness import H, case_of, golden, CELL
    h = H()
    toks, err, stat, probe = h.run(c, bn=40, rot=1)
"""
import importlib.util
import io
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = 'v2111-us4-c2c8-segrot'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2102-c3-csr-unlock', 'op_kernel', 'radius.cpp')
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
DRV = os.path.join(HERE, 'drv_us4.cpp')
SHIM = os.path.join(HERE, 'shim_us4.h')
OUTD = os.path.join(HERE, '_out')
PROBE_MACRO = 'V2111_PROBE'


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ABMOD = _load(AB, 'ab2dt')
REF = ABMOD.REF
SIM = ABMOD.SIM
np = ABMOD.np

# 与 v2022/v2024 两个 8/8 Pass 的包完全同一格：wrap 池 + 全量覆盖 + attr 全局号 + 扫描序 first-K，
# 且 `b >= bx` **钳末批**（= 内核里 `xb = (b < bx) ? b : bx - 1` 的逐字同式）。
CELL = REF._CELL_BY_NAME['wrap-attr-global-scan-beyondclamp']


def case_of(name, n, m, d, k, r=6.0, ign=False, dtype='f32', seed=1, same=False,
            half=400, tailhit=False, bx=1, by=1):
    return ABMOD.case_of(name, n, m, d, k, r, ign=ign, dtype=dtype, seed=seed,
                         same=same, half=half, tailhit=tailhit, bx=bx, by=by)[1]


def golden(case, cell=None):
    return REF.golden(case, CELL if cell is None else cell)


class H(object):
    def __init__(self, kernel=KERNEL, tag=''):
        self.kernel = kernel
        self.tag = tag or ('v2111' if kernel == KERNEL else 'other')
        os.makedirs(OUTD, exist_ok=True)
        self.exe = self._build()
        self._n = 0

    def _build(self):
        with io.open(SHIM, encoding='utf-8') as f:
            shim = f.read()
        with io.open(DRV, encoding='utf-8') as f:
            drv = f.read()
        drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
        core = SIM.extract_core(self.kernel)
        parts = [
            '// 自动生成，勿手改（build/v2111_verify/harness.py）  %s  thin-path' % self.tag,
            SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF,
            shim,
            'using namespace AscendC;',
            '#define RADIUS_HAVE_VEC 1',
            core, drv,
        ]
        tu = os.path.join(OUTD, '_tu_%s.cpp' % self.tag)
        with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(parts))
        exe = os.path.join(OUTD, '_%s.exe' % self.tag)
        cmd = [ABMOD.GXX, '-O2', '-std=c++17', '-w', '-D' + PROBE_MACRO,
               '-o', exe, tu]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                           errors='replace')
        if p.returncode != 0:
            sys.stderr.write((p.stdout or '') + (p.stderr or ''))
            raise SystemExit('编译失败: %s' % self.tag)
        return exe

    def run(self, case, bn=1, rot=0):
        self._n += 1
        casef = os.path.join(OUTD, '_case_%d_%d.txt' % (os.getpid(), self._n))
        outf = os.path.join(OUTD, '_out_%d_%d.txt' % (os.getpid(), self._n))
        REF.dump_case(case, casef)
        p = subprocess.run([self.exe, casef, outf, '1', str(bn), '0', '0', '0', str(rot)],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        err = (p.stderr or '') + (p.stdout or '')
        stat = parse_stat(err)
        if p.returncode != 0:
            return None, err, stat, None
        with io.open(outf, 'rb') as f:
            raw = f.read()
        toks = [int(t) for t in raw.split()]
        return toks, err, stat, stat.get('probe')


PAT = re.compile(r'([A-Za-z_]+)=(-?[0-9]+)')


def parse_stat(err):
    """取 US4 行 + US4SUM + PROBE：
    {'bids': [(bid, ok, nq, q0, q1, mb)], 'sum': {...}, 'probe': {...}}
    ok: 1 = 薄路命中, 0 = 回退父包 arm, 2 = 零槽
    """
    d = {'bids': [], 'sum': None, 'probe': None}
    for ln in err.split('\n'):
        if 'US4 bid=' in ln:
            it = {k: int(v) for k, v in PAT.findall(ln)}
            d['bids'].append((it.get('bid', -1), it.get('ok', -1), it.get('nq', 0),
                              it.get('q0', 0), it.get('q1', 0), it.get('mb', 0)))
        elif 'US4SUM ' in ln:
            d['sum'] = {k: int(v) for k, v in PAT.findall(ln)}
        elif 'PROBE ' in ln:
            d['probe'] = {k: int(v) for k, v in PAT.findall(ln)}
    return d


def cmp_tokens(got, want):
    """返回 (n_mismatch, first_index)；got=None 表示崩溃，长度/头不符返回 -2"""
    if got is None:
        return -1, -1
    flat = want.reshape(-1)
    if int(flat.size) % 2 != 0:
        raise SystemExit('golden 元素数不是 2 的倍数: %d' % int(flat.size))
    E = int(flat.size) // 2
    if len(got) != 2 * E + 1 or got[0] != E:
        return -2, 0
    bad = 0
    first = -1
    for t in range(2 * E):
        if got[t + 1] != int(flat[t]):
            if first < 0:
                first = t
            bad += 1
    return bad, first


def cmp_out(a, b):
    """两份内核输出（令牌列表，含头部 E）逐元素比。返回 (n_mismatch, first_index)。"""
    if a is None or b is None:
        return -1, -1
    if len(a) != len(b):
        return -3, 0
    bad = 0
    first = -1
    for t in range(len(a)):
        if a[t] != b[t]:
            if first < 0:
                first = t
            bad += 1
    return bad, first
