# -*- coding: utf-8 -*-
"""v2107 独立验证脚手架：把**薄路径**编进本地 CPU 桩并对拍。

## 为什么必须另建（不是重复劳动）

build/_suite_vec.py 与 build/v1032_pc.py 都把 [CORE-BEGIN]..[CORE-END] 抽出来编，
但它们用的驱动是 build/research/2dtile/drv.cpp，里面调的是
RadiusRunRange<DD, FP16>(a) -- SMALL_US **默认 false** ==> **永远不进 RadiusSmallDirect**。
本包的两处改动全在那个函数里（D=3 解交错 + Tb 4->8）==> 那两道门对本包是**结构性盲区**，
全绿只等于"旧路自比旧路"（AGENTS 9-20 的同一类陷阱）。

==> 本目录自带 drv_us4.cpp（父驱动整份复制，只改两处调用点 + 加一行 US4 统计），
   用它把薄路径真跑起来。

## 用法（三个验证脚本共用）

    from harness import H, case_of, golden
    h = H()                      # 编译一次，缓存 exe
    toks, err, stat = h.run(case, bn=1)
    bad, first = cmp_tokens(toks, golden(case))
"""
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = 'v2107-us4-d3mask-tb8'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2104-combo-c3c6-csr', 'op_kernel', 'radius.cpp')
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
DRV = os.path.join(HERE, 'drv_us4.cpp')
# 私有桩副本（冻结区的 shim2dt.h 缺父系 v2045+ 的 5 个 API，见 mk_shim.py）：
SHIM = os.path.join(HERE, 'shim_us4.h')
OUTD = os.path.join(HERE, '_out')

# 题面契约格（与 tools/radius_ref.py 的 DEFAULT_CELL 同义，只把 excl 从 'none' 换成 'attr'）：
#   window='closed' 扫 px[b]..px[b+1]、order='scan' 取扫描序前 K、band='le' 用 d2 <= r2、
#   trunc='first' 取前 K 条、slots='global' 槽位基址 = i*K、excl='attr' ==>
#   ignore_same 真时剔除 j == i（全局号，题面 L279），假时不剔除。
CELL = dict(window='closed', excl='attr', jframe='global', order='scan',
            beyond='empty', batch='py', start='px', band='le', trunc='first',
            slots='global')


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ABMOD = _load(AB, 'ab2dt')
REF = ABMOD.REF
SIM = ABMOD.SIM
np = ABMOD.np


def case_of(name, n, m, d, k, r=6.0, ign=False, dtype='f32', seed=1, same=False,
            half=400, tailhit=False, bx=1, by=1):
    # ab2dt.case_of 返回 (name, case)；这里只交出 case（名字由调用方自己留着打日志）
    return ABMOD.case_of(name, n, m, d, k, r, ign=ign, dtype=dtype, seed=seed,
                         same=same, half=half, tailhit=tailhit, bx=bx, by=by)[1]


def golden(case, cell=None):
    return REF.golden(case, CELL if cell is None else cell)


class H(object):
    def __init__(self, kernel=KERNEL, tag=''):
        self.kernel = kernel
        self.tag = tag or ('v2107' if kernel == KERNEL else 'other')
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
            '// 自动生成，勿手改（build/v2107_verify/harness.py）  %s  thin-path' % self.tag,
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
        p = subprocess.run([ABMOD.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0:
            sys.stderr.write((p.stdout or '') + (p.stderr or ''))
            raise SystemExit('编译失败: %s' % self.tag)
        return exe

    def run(self, case, bn=1):
        self._n += 1
        casef = os.path.join(OUTD, '_case_%d_%d.txt' % (os.getpid(), self._n))
        outf = os.path.join(OUTD, '_out_%d_%d.txt' % (os.getpid(), self._n))
        REF.dump_case(case, casef)
        p = subprocess.run([self.exe, casef, outf, '1', str(bn), '0', '0', '0'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        # US4 每核行走 stderr，US4SUM 汇总行走 stdout ⇒ 两股都要解析
        err = (p.stderr or '') + (p.stdout or '')
        stat = parse_stat(err)
        if p.returncode != 0:
            return None, err, stat
        with io.open(outf, 'rb') as f:
            raw = f.read()
        toks = [int(t) for t in raw.split()]
        return toks, err, stat


def parse_stat(err):
    """取 US4 行：{'bids': [(bid, ok, nq, q0, q1)], 'sum': {...}}；ok: 1=薄路, 0=回退, 2=零槽"""
    d = {'bids': [], 'sum': None}
    pat = __import__('re').compile(r'([A-Za-z_]+)=(-?[0-9]+)')
    for ln in err.split('\n'):
        if 'US4 bid=' in ln:
            it = {k: int(v) for k, v in pat.findall(ln)}
            d['bids'].append((it.get('bid', -1), it.get('ok', -1), it.get('nq', 0),
                              it.get('q0', 0), it.get('q1', 0)))
        elif 'US4SUM ' in ln:
            d['sum'] = {k: int(v) for k, v in pat.findall(ln)}
    return d


def cmp_tokens(got, want):
    """返回 (n_mismatch, first_index)；got=None 表示崩溃，长度/头不符返回 -2

    golden 是 (2, M*K) 的 int64；输出文件是 "E" + row0(E 个) + row1(E 个)，
    所以 E = want.size // 2（早期版本把 E 取成 want.size，导致恒 -2，已修）。
    """
    if got is None:
        return -1, -1
    flat = want.reshape(-1)
    if int(flat.size) % 2 != 0:
        raise SystemExit('golden 元素数不是 2 的倍数: %d' % int(flat.size))
    E = int(flat.size) // 2
    # 输出文件 = "E" + row0(E 个) + row1(E 个)  ==> 令牌数必须是 2E+1（早期写成 E+1，恒 -2，已修）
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
