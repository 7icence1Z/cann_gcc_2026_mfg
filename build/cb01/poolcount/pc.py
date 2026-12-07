# -*- coding: utf-8 -*-
"""build/cb01/poolcount/pc.py —— cells 臂（RadiusCellGroup / RadiusCellExact）的**纯计数**插桩。

只回答九个量，全部来自**在内存里给内核打点**（不碰 `ops/` 一个字节）：
  1 每核 `RadiusCellExact` 调用次数        2 每次调用的 `used`
  3 每次调用的 `nq`                        4 每核 slab 迭代次数
  5 每 slab 的 `len`                       6 每 slab 盒筛后 `count`（= `GatherMask` 的 selv）
  7 flush 两条路径各几次                   8 每次 Exact 的 `al = (used+63)&~63`（÷64 = 内层迭代数）
  9 L1555 早退门进几次 / 真 `continue` 几次    + 附加：每查询 `nh`（= 池内真实命中数，用来算 Σ_q c_q）

做法与 `build/cb01/planA/cov.py` 同一套：`build/research/2dtile/{shim2dt.h, drv.cpp}` + 冻结的
`tools/{radius_ref.py, radius_hostsim.py}`，探针只在临时 TU 里（`build/cb01/poolcount/_pc/`）。

fixture **自造**（不用 `v1032_pc.py` 的 `cells-c4like-dense64`，那个 half=4 是 h≫k 的相反区域）：
均匀浮点，盒边长由「目标 h」反解 ⇒ 见 `hcurve()`。

用法：
    python -B build\\cb01\\poolcount\\pc.py            # 全部（h 曲线 → 定 r → 跑 c4/c5）
    python -B build\\cb01\\poolcount\\pc.py --honly    # 只扫 h(r)
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
KPKG = 'v940-c2vec'
KERNEL = os.path.join(ROOT, 'ops', 'radius', KPKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_pc')
os.makedirs(OUTD, exist_ok=True)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ab = _load(AB, 'ab2dt')
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())
REF = ab.REF
SIM = ab.SIM
GXX = ab.GXX
SHIM = ab.SHIM
DRV = ab.DRV
assert os.path.isfile(KERNEL), KERNEL

PFX = '[PC]'
PC_DEFS = (
    '#define PC_NC    "%s nc v=%%d q0=%%ld q1=%%ld m=%%ld n=%%ld k=%%ld\\n"\n'
    '#define PC_SIZE  "%s size v=%%d cell=%%d q0=%%ld q1=%%ld epoch=%%ld\\n"\n'
    '#define PC_GRP   "%s grp nq=%%d first=%%d q0=%%ld q1=%%ld epoch=%%ld'
    ' lo0=%%f hi0=%%f lo1=%%f hi1=%%f lo2=%%f hi2=%%f\\n"\n'
    '#define PC_SLAB  "%s slab st=%%d len=%%d al=%%d used0=%%d q0=%%ld first=%%d\\n"\n'
    '#define PC_SEL   "%s sel cnt=%%ld used0=%%d q0=%%ld first=%%d st=%%d\\n"\n'
    '#define PC_FL    "%s flush used=%%d ge=%%d last=%%d q0=%%ld first=%%d\\n"\n'
    '#define PC_EX    "%s ex used=%%d nq=%%d al=%%d first=%%d q0=%%ld epoch=%%ld\\n"\n'
    '#define PC_NH    "%s nh nh=%%ld used=%%d q=%%d nq=%%d first=%%d q0=%%ld\\n"\n'
    '#define PC_GATE  "%s gate nh=%%ld cnt=%%d k=%%ld q0=%%ld first=%%d q=%%d\\n"\n'
    '#define PC_DMA   "%s dma nh=%%ld cnt=%%d k=%%ld q0=%%ld first=%%d q=%%d\\n"\n'
    '#define PC_NIT   "%s nit nit=%%d cnt0=%%d cnt=%%d nh=%%ld q=%%d first=%%d q0=%%ld\\n"\n'
    '#define PC_FILL  "%s fill end=%%d used=%%d cnt=%%ld q0=%%ld first=%%d st=%%d\\n"\n'
) % ((PFX,) * 12)

# ------------------------------------------------------------------ 探针锚点
A_NC = '    const int nc = (a.n > 32768) ? 40 : 80;'
P_NC = (A_NC + '\n    { std::fprintf(stderr, PC_NC, (int)nc, (long)a.q0, (long)a.q1,'
        ' (long)a.m, (long)a.n, (long)a.k); }')

A_SIZE = '            int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);'
P_SIZE = (A_SIZE + '\n            { std::fprintf(stderr, PC_SIZE, (int)size, (int)cell,'
          ' (long)a.q0, (long)a.q1, (long)epoch); }')

A_GRP = ('        u.counts.SetValue(q,0);\n'
         '    }\n'
         '    int used=0;')
P_GRP = ('        u.counts.SetValue(q,0);\n'
         '    }\n'
         '    { std::fprintf(stderr, PC_GRP, (int)nq, (int)first, (long)a.q0, (long)a.q1,'
         ' (long)epoch, (double)lo[0], (double)hi[0], (double)lo[1], (double)hi[1],'
         ' (double)lo[2], (double)hi[2]); }\n'
         '    int used=0;')

A_SLAB = '        int len = a.n-st < u.slab ? (int)(a.n-st) : u.slab;'
P_SLAB = (A_SLAB + '\n        { std::fprintf(stderr, PC_SLAB, (int)st, (int)len,'
          ' (int)((len+63)&~63), (int)used, (long)a.q0, (int)first); }')

A_SEL = '        int end = used+(int)count;'
P_SEL = ('        { std::fprintf(stderr, PC_SEL, (long)count, (int)used, (long)a.q0,'
         ' (int)first, (int)st); }\n'
         + A_SEL)

A_FL = '        if (used && (used>=u.packet || st+len==a.n)) {'
P_FL = ('        { std::fprintf(stderr, PC_FL, (int)used, (int)((int)used>=(int)u.packet),'
        ' (int)(st+len==a.n), (long)a.q0, (int)first); }\n'
        + A_FL)

A_EX = ('    const int al = (used+63)&~63;\n'
        '    int pending = 0;')
P_EX = (A_EX.replace('    int pending = 0;',
                     '    { std::fprintf(stderr, PC_EX, (int)used, (int)nq, (int)al,'
                     ' (int)first, (long)a.q0, (long)epoch); }\n'
                     '    int pending = 0;'))

A_NH = ('        GatherMask(u.hits, u.packed(3).ReinterpretCast<int32_t>(),'
        ' u.mask.ReinterpretCast<uint32_t>(),\n'
        '                   true,(uint32_t)used,{1,1,0,0},nh);')
P_NH = (A_NH + '\n        { std::fprintf(stderr, PC_NH, (long)nh, (int)used, (int)q,'
        ' (int)nq, (int)first, (long)a.q0); }')

A_GATE = ('        if (count == 0 && (int)nh >= (int)a.k && a.k <= 256) {\n'
          '            const int kk = (int)a.k;')
P_GATE = ('        if (count == 0 && (int)nh >= (int)a.k && a.k <= 256) {\n'
          '            { std::fprintf(stderr, PC_GATE, (long)nh, (int)count, (long)a.k,'
          ' (long)a.q0, (int)first, (int)q); }\n'
          '            const int kk = (int)a.k;')

A_DMA = ('                u.counts.SetValue(q, kk);\n'
         '                continue;')
P_DMA = ('                { std::fprintf(stderr, PC_DMA, (long)nh, (int)count, (long)a.k,'
         ' (long)a.q0, (int)first, (int)q); }\n'
         + A_DMA)

# 命中循环的**实际迭代数**（`j<nh && count<a.k` 会提前收手，未必等于 nh）
A_NIT = '        for (int j=0; j<(int)nh && count<a.k; ++j) {'
P_NIT = ('        int _nit=0; int _cnt0=count;\n'
         + A_NIT.replace('++j) {', '++j) { ++_nit;'))
A_NIT2 = ('        u.counts.SetValue(q,count);\n'
          '        pending += count < a.k;')
P_NIT2 = ('        u.counts.SetValue(q,count);\n'
          '        { std::fprintf(stderr, PC_NIT, (int)_nit, (int)_cnt0, (int)count, (long)nh,'
          ' (int)q, (int)first, (long)a.q0); }\n'
          '        pending += count < a.k;')

# 每个 slab 的尾部填充槽数（`used` 按 8 对齐 ⇒ 0~7 个）
A_FILL = '        used = (end+7)&~7;'
P_FILL = (A_FILL + '\n        { std::fprintf(stderr, PC_FILL, (int)end, (int)used, (long)count,'
          ' (long)a.q0, (int)first, (int)st); }')

PROBES = [('nc', A_NC, P_NC), ('size', A_SIZE, P_SIZE), ('grp', A_GRP, P_GRP),
          ('slab', A_SLAB, P_SLAB), ('sel', A_SEL, P_SEL), ('flush', A_FL, P_FL),
          ('ex', A_EX, P_EX), ('nh', A_NH, P_NH), ('gate', A_GATE, P_GATE),
          ('dma', A_DMA, P_DMA), ('nit', A_NIT, P_NIT), ('nit2', A_NIT2, P_NIT2),
          ('fill', A_FILL, P_FILL)]


def instrument(core):
    for name, a, r in PROBES:
        n = core.count(a)
        if n != 1:
            raise SystemExit('探针锚点 `%s` 在内核里命中 %d 次（应 1）⇒ 结构与预期不符，拒绝出数。'
                             % (name, n))
        core = core.replace(a, r)
    return core


def compose(tag):
    with io.open(SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = instrument(SIM.extract_core(KERNEL))
    parts = ['// 自动生成，勿手改（build/cb01/poolcount/pc.py） %s 探针版' % KPKG,
             SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF, shim, 'using namespace AscendC;',
             PC_DEFS, '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_pc_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_pc_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('探针版编译失败')
    return exe


# ------------------------------------------------------------------ fixture
def mk(name, n, m, d, k, r, side, dtype='f32', seed=1):
    rng = np.random.default_rng(seed)
    gx = (rng.random((n, d)) * side).astype(np.float32)
    gy = (rng.random((m, d)) * side).astype(np.float32)
    if dtype == 'f16':
        # 冻结的 `radius_ref.dump_case` 拒绝写入"f16 不可精确表示"的坐标
        # （`_encode_floats` 会 raise）。先把坐标舍到 fp16 再当 float32 存 ⇒ 逐位可表。
        gx = gx.astype(np.float16).astype(np.float32)
        gy = gy.astype(np.float16).astype(np.float32)
    return (name, REF._mk_case(gx, gy, r, k, [0, n], [0, m],
                              ignore_same=False, dtype=dtype))


def eff(c):
    """内核**实际看到**的坐标（fp16 会先舍入）与 r2。"""
    dt = np.float16 if c.dtype == 'f16' else np.float32
    x = c.x.astype(dt).astype(np.float32)
    y = c.y.astype(dt).astype(np.float32)
    return x, y, np.float32(c.r) * np.float32(c.r)


def hits_per_query(c, chunk=256):
    """逐查询的真实命中数（**与内核同一谓词**：fp32 下 Σ(x_d−y_d)² ≤ r2）。
    返回每个查询的命中数组（长度 m）。d=2/3 都按内核的「先 Mul 再 Add」顺序累加。"""
    x, y, r2 = eff(c)
    m, n = y.shape[0], x.shape[0]
    out = np.zeros(m, dtype=np.int64)
    for s in range(0, m, chunk):
        yy = y[s:s + chunk]
        dist = np.zeros((yy.shape[0], n), dtype=np.float32)
        for d in range(x.shape[1]):
            v = yy[:, d:d + 1] - x[None, :, d]
            v = v * v
            dist = dist + v if d else v
        out[s:s + chunk] = (dist <= r2).sum(axis=1)
    return out


def stat(a):
    import statistics
    a = [int(v) for v in a]
    if not a:
        return dict(n=0)
    return dict(n=len(a), min=min(a), med=statistics.median(a), max=max(a),
                mean=sum(a) / float(len(a)), sum=sum(a))


# ------------------------------------------------------------------ 解析
def parse(err):
    ev = {k: [] for k in ('nc', 'size', 'grp', 'slab', 'sel', 'flush', 'ex',
                          'nh', 'gate', 'dma', 'nit', 'fill')}
    ev['_seq'] = []
    for ln in (err or '').split('\n'):
        ln = ln.strip()
        if not ln.startswith(PFX):
            continue
        b = ln[len(PFX):].strip()
        head, rest = b.split(' ', 1)
        kv = {}
        for it in rest.split():
            if '=' in it:
                k, v = it.split('=', 1)
                try:
                    kv[k] = int(v)
                except ValueError:
                    kv[k] = float(v)
        ev[head].append(kv)
        ev['_seq'].append((head, kv))
    return ev
