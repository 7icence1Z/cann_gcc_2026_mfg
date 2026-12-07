# -*- coding: utf-8 -*-
"""seg 路 **`bhead` 两段入口** 专用 A/B 对拍台（本机 shim，不需要真机）。

为什么要单开这一套（这是本仓目前唯一的覆盖空洞）：
  `_suite_seg.py` 只跑 `probe=1, bhead=0` ⇒ 它覆盖的是 `RadiusScanQuery` 里 `v313` 那条入口。
  但判题的两格多批形状里，**只有 c2 走 `v313`**：
    host：`gate322 = (bx>1||by>1) && (fp16 || k>=64 || d>=3) && n<131072`
          `args_.probe = !(单批 ∧ m*k==2400) && !gate322`、`args_.bhead = gate322`
    c2 = fp32、k<64、d=2 ⇒ gate322 假 ⇒ probe=1、bhead=0 ⇒ `v313`
    c8 = **fp16**      ⇒ gate322 真 ⇒ probe=0、bhead=1 ⇒ **`bhead` 两段**
  ⇒ 任何只改 `v313` 支的包，对判题上的 fp16 多批形状**零效果**。本套件就是给这条入口上的门禁。

编两列（同 shim2dt.h / 同 drv.cpp / 同 ab2dt.case_of）：
  A 列 = 不定义 RADIUS_HAVE_VEC（逐查询标量）
  B 列 = 定义   RADIUS_HAVE_VEC（向量臂）
每个用例跑**两遍**：
  ① `probe=1, bhead=0`（v313 支）        —— 期望：全部用例 `gmskB > 0`
  ② `probe=0, bhead=1`（bhead 两段支）   —— 期望：**fp16 用例 `gmskB > 0`**、
                                            fp32 用例 `gmskB == 0`（本发只动 fp16 ⇒ fp32∧bhead 必须是精确 no-op）
两遍都必须 A==B（逐字节）。

用法：
  python -X utf8 -B build\\_suite_segb.py [包名，默认 v550-seghalf]
退出码 0 = 全绿。
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v550-seghalf'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_suite_segb')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_b_%d.txt' % os.getpid())


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/_suite_segb.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量 RadiusScanQuery',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


# 形状矩阵：前 8 格与 `_suite_seg.py` 逐一对应（便于两套读数直接对表），
# 后 5 格是**只在本套件里才有意义**的 fp16 组合（因为判题上 fp16∧多批必然走 bhead）。
#   `bx=2, by=4` 那两格专门打"越界查询钳到末批"的分支：py=[0,5,10,15] ⇒ i>=15 时 b=3 >= bx=2
#   ⇒ 上游把 `xbe` 钳到 `n` ⇒ 两段 = `[xb,n)` + `[0,n)`（`bhead` 里唯一与 `v313` 形状不同的路径）。
#   name                  n     m    d  k   r     dtype  ign   same  bx by half
CASES = [
    ('seg-n512-d2-k16',      512,  20, 2, 16, 6.0,  'f32', False, False, 2, 2, 400),
    ('seg-n1024-d2-k16',    1024,  20, 2, 16, 6.0,  'f32', False, False, 2, 2, 400),
    ('seg-n2500-d2-k16',    2500,  20, 2, 16, 6.0,  'f32', False, False, 2, 2, 400),
    ('seg-n1024-d3-k16',    1024,  20, 3, 16, 6.0,  'f32', False, False, 2, 2, 120),
    ('seg-n1024-f16-k16',   1024,  20, 2, 16, 6.0,  'f16', False, False, 2, 2, 400),
    ('seg-n512-k4-dense',    512,  20, 2, 4,  12.0, 'f32', False, False, 2, 2, 4),
    ('seg-by4-n1024-k8',    1024,  20, 2, 8,  6.0,  'f32', False, False, 2, 4, 400),
    ('seg-ign-n1024',       1024, 1024, 2, 16, 6.0, 'f32', True,  True,  2, 2, 400),
    ('bhead-f16-n2500-d2',  2500,  20, 2, 16, 6.0,  'f16', False, False, 2, 2, 400),
    ('bhead-f16-n1024-d3',  1024,  20, 3, 8,  6.0,  'f16', False, False, 2, 2, 120),
    ('bhead-f16-k4-dense',   512,  20, 2, 4,  12.0, 'f16', False, False, 2, 2, 4),
    ('bhead-f16-by4-k8',    1024,  20, 2, 8,  6.0,  'f16', False, False, 2, 4, 400),
    ('bhead-f16-ign',       1024, 1024, 2, 16, 6.0, 'f16', True,  True,  2, 2, 400),
]

# 两个入口：(tag, probe, bhead, 期望 B 列有向量臂的 dtype 集合, 期望 B 列必须是标量的 dtype 集合)
RUNS = [
    ('v313 ', 1, 0, ('f32', 'f16'), ()),
    ('bhead', 0, 1, ('f16',),       ('f32',)),
]


def parse_stat(err):
    """drv.cpp 的 ST2/ST3（gather / CompareScalar 计数）不在 ab2dt.parse_stat 的范围内 ⇒ 自己解析。
    `gmsk` = `GatherMask` 调用次数 ⇒ 它就是"向量支真的执行了"的探针。"""
    d = {}
    for ln in (err or '').split('\n'):
        for pre in ('STAT ', 'GATE ', 'ST2 ', 'ST3 '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=', 1)
                        try:
                            d[k] = int(v)
                        except ValueError:
                            pass
    return d


def toks(raw):
    return raw.split()


def decode_diff(rA, rB, m, k):
    ta, tb = toks(rA), toks(rB)
    if len(ta) != len(tb):
        return ['长度不同: A=%d tokens B=%d tokens（E 都不一致）' % (len(ta), len(tb))], 1, {}
    E = m * k
    diffs = [t for t in range(len(ta)) if ta[t] != tb[t]]
    lines = []
    for t in diffs[:6]:
        if t == 0:
            lines.append('@0  E: A=%s B=%s' % (ta[t], tb[t]))
            continue
        u = t - 1
        row = 0 if u < E else 1
        slot = u % E
        q = slot // k if k > 0 else -1
        c = slot % k if k > 0 else -1
        lines.append('@%d  row%d q=%d c=%d (slot=%d): A=%s B=%s' % (
            t, row, q, c, slot, ta[t], tb[t]))
    if len(diffs) > 6:
        lines.append('...（共 %d 个 token 不一致，只列前 6 个）' % len(diffs))
    byq = {}
    for t in diffs:
        if t == 0:
            continue
        u = t - 1
        row = 0 if u < E else 1
        slot = u % E
        q = slot // k if k > 0 else -1
        byq[(row, q)] = byq.get((row, q), 0) + 1
    return lines, len(diffs), byq


def main():
    print('== seg bhead 套件：%s   (%d 个用例 × 2 入口 × 2 列) ==' % (PKG, len(CASES)))
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad = 0
    for (tag, probe, bhead, wants, must0) in RUNS:
        print('-- 入口 %s (probe=%d, bhead=%d) --' % (tag.strip(), probe, bhead))
        for (name, n, m, d, k, r, dt, ign, same, bx, by, half) in CASES:
            seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
            _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                                same=same, bx=bx, by=by, half=half)
            oA = os.path.join(OUTD, '%s.%s.%s.A.txt' % (PKG, tag.strip(), name))
            oB = os.path.join(OUTD, '%s.%s.%s.B.txt' % (PKG, tag.strip(), name))
            rA, eA = ab.run(exA, c, oA, 1, 0, probe, bhead)
            rB, eB = ab.run(exB, c, oB, 1, 0, probe, bhead)
            if rA is None or rB is None:
                print('  %-22s 运行失败 A=%s B=%s' % (name, eA, eB))
                bad += 1
                continue
            sA = parse_stat(eA)
            sB = parse_stat(eB)
            gmskA = sA.get('gmsk', -1)
            gmskB = sB.get('gmsk', -1)
            info = 'gmsk A=%s B=%s dc B=%s' % (gmskA, gmskB, sB.get('dc', -1))
            if rA != rB:
                lines, nd, byq = decode_diff(rA, rB, m, k)
                print('  %-22s A==B: False  %s' % (name, info))
                print('      %d 个 token 不一致；按 (row, query) 分布：%s' % (
                    nd, ', '.join('r%dq%d:%d' % (rw, qq, cc)
                                  for (rw, qq), cc in sorted(byq.items())[:8])))
                for ln in lines:
                    print('        ' + ln)
                bad += 1
                continue
            # 探针判据：证明"这遍到底跑没跑向量支"——否则 A==B 可能是空跑
            if dt in wants and not (gmskB > 0):
                print('  %-22s A==B: True   %s   <-- 红：期望向量支执行但 gmsk=0（空跑）' % (name, info))
                bad += 1
                continue
            if dt in must0 and gmskB != 0:
                print('  %-22s A==B: True   %s   <-- 红：本入口该 dtype 应保持标量（本发只动 fp16）' % (name, info))
                bad += 1
                continue
            note = '  (向量臂已执行)' if gmskB > 0 else '  (标量，按设计)'
            print('  %-22s A==B: True   %s%s' % (name, info, note))
        print('')
    print('RESULT: %s   (%d 处不一致 / 共 %d 格 × %d 入口)' % (
        'PASS' if bad == 0 else 'FAIL', bad, len(CASES), len(RUNS)))
    return 0 if bad == 0 else 1


sys.exit(main())
