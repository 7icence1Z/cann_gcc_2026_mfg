# -*- coding: utf-8 -*-
"""v2120-t30-combo 的定向验证（唯一变量：µs 四格成本模型的**适用形状集**从「单批 ∧ 单 y 批」
扩到 kernel 薄路径真正会接的所有形状；两个价 CB/CQ 一字未动）。

## 为什么必须另建，而不是只跑五道门禁

1. _prefire_check.py 只看 op_kernel：本包 kernel **与父包逐字节相同** ⇒ 它对唯一变量零覆盖。
2. _suite_vec.py / _suite_seg.py 的驱动自己算 tiling ⇒ **op_host 一行都不跑**。
3. 本包的改动全部落在「给某个形状选几个核」上，而**所有门禁都跑 bn=1**（AGENTS §9 ⑳）
   ⇒ 必须另跑判题拓扑与「模型选出的核数」。

## 三道证据

A) **host 模型原文抽出 + 同进程 A/B**：把父包与子包的成本模型代码块**原文**各包成一个函数，
   用 g++ 编进同一个 TU，逐形状扫描 ⇒ ① 子包对 c1/c7 形状（单批单 y 批）**逐位等于父包**；
   ② 非薄路径形状**一个都不许动**；③ 任何动作都要满足 kernel 入口的每一条闸
   （nq<=16 ∧ (nq+1)*k<=1024 ∧ 形状本身在薄路径集合里）；④ cap 只降不升、恒 ∈[1,40]。
   ⚠️ 这是**唯一**能验到本包改动的手段（见上 1/2）。
B) **kernel 侧可行域**：模型把 B 从 14/15 降到 4~9 之后，薄路径**还进得去吗**？
   用 build/v2120_verify_us4/ 的私有驱动（照判题机入口的同一套分段 + 同一条 segRot=segB）
   在**模型选出的核数**上逐个跑「每核 ok=1（不回退）+ Σnq==m + 与 golden 逐字节相等」。
   这一项是"模型假了会怎样"的正面证据：任一核回退 ⇒ 收益归零，本包必须回滚。
C) **多批支 A/B**：bx>1 的形状在 rot=0（父包 arm = RadiusRunSegRange）与 rot=1（multiB）
   下输出必须逐元素相等 —— 保证"降 B 之后走的仍是语义等价的那条支"。

用法：python -B build/v2120_verify_us4.py
"""
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2120-t30-combo'
PARENT = 'v2116-t29-combo'
HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
PHOST = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_host', 'radius.cpp')
VER = os.path.join(ROOT, 'build', 'v2120_verify_us4')
OUTD = VER
os.makedirs(OUTD, exist_ok=True)
GXX = r'C:\mingw64\bin\g++.exe'
FAIL = []
MK_A = '[v2093 \u00b7 L1] \u00b5s \u56db\u683c\u7684 cap'
END_A = 'if (cap < block_dim)'


def fail(msg):
    FAIL.append(msg)
    print('  FAIL ' + msg)


# ---------------------------------------------------------------- A) host 模型
def extract_cap(host_path):
    """抽 [v2093] 起点 到 if (cap < block_dim) 之间的原文（不含两端）。"""
    lines = io.open(host_path, encoding='utf-8').read().split('\n')
    i0 = None
    for i, l in enumerate(lines):
        if MK_A in l:
            i0 = i
            break
    if i0 is None:
        raise SystemExit('A0 在 %s 里找不到起点标记' % host_path)
    for j in range(i0, len(lines)):
        if END_A in lines[j]:
            return '\n'.join(lines[i0:j])
    raise SystemExit('A0 在 %s 里找不到收尾行' % host_path)


FUNC_HEAD = '''
static int cap_of_%(tag)s(int64_t m, int64_t n, int64_t k, int64_t d,
                          int64_t bx, int64_t by, float r,
                          uint32_t SMALL_US, ge::DataType dtype_x,
                          bool wide_axis, int32_t bdim) {
    const int32_t block_dim = bdim;
    (void)dtype_x; (void)wide_axis; (void)SMALL_US;
'''


def build_hostcap():
    blk_new = extract_cap(HOST)
    blk_par = extract_cap(PHOST)
    if '114 * ' not in blk_new or '103' not in blk_new:
        fail('A0 子包抽出块里看不到 114 / 3% 常量')
    if 'v2119' not in blk_new:
        fail('A0 子包抽出块里看不到 v2119 标记（抽错块了）')
    if 'v2119' in blk_par:
        fail('A0 父包抽出块里出现了 v2119 标记（A/B 会退化成自比）')
    src = '\n'.join([
        '#include <cstdio>',
        '#include <cstdint>',
        'namespace ge { enum DataType { DT_FLOAT = 0, DT_FLOAT16 = 1 }; }',
        FUNC_HEAD % {'tag': 'v2116'},
        blk_par,
        '    return (cap < block_dim) ? cap : block_dim;',
        '}',
        FUNC_HEAD % {'tag': 'v2119'},
        blk_new,
        '    return (cap < block_dim) ? cap : block_dim;',
        '}',
        'int main() {',
        '  long long _m, _n, _k, _d, _bx, _by, _su, _wd, _f16, _bd;',
        '  double _r;',
        '  while (scanf("%lld %lld %lld %lld %lld %lld %lf %lld %lld %lld %lld",',
        '               &_m, &_n, &_k, &_d, &_bx, &_by, &_r, &_su, &_wd, &_f16, &_bd) == 11) {',
        '    const ge::DataType dt = (_f16 != 0) ? ge::DT_FLOAT16 : ge::DT_FLOAT;',
        '    const int o1 = cap_of_v2116(_m, _n, _k, _d, _bx, _by, (float)_r,',
        '                                (uint32_t)_su, dt, _wd != 0, (int32_t)_bd);',
        '    const int o2 = cap_of_v2119(_m, _n, _k, _d, _bx, _by, (float)_r,',
        '                                (uint32_t)_su, dt, _wd != 0, (int32_t)_bd);',
        '    printf("%d %d\\n", o1, o2);',
        '  }',
        '  return 0;',
        '}',
    ])
    tu = os.path.join(OUTD, '_hostcap_v2119.cpp')
    exe = os.path.join(OUTD, '_hostcap_v2119.exe')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        fail('A1 抽出块编译失败：' + ((p.stderr or '') + (p.stdout or ''))[-800:])
        return None, None, None
    print('  A) 抽出块编译 OK（父 %d B / 子 %d B，同一 TU、同一次 printf）'
          % (len(blk_par), len(blk_new)))
    return exe, blk_par, blk_new


def run_cap(exe, items):
    buf = ['%d %d %d %d %d %d %.6f %d %d %d %d' % it for it in items]
    p = subprocess.run([exe], input='\n'.join(buf) + '\n', capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    out = []
    for ln in p.stdout.strip().split('\n'):
        f = ln.split()
        if len(f) == 2:
            out.append((int(f[0]), int(f[1])))
    return out


def kernel_thin_ok(m, n, k, d, bx, by, r, su, f16):
    """kernel 侧薄路径集合的**独立**复刻（L5384 fastOK + L5383 segB + L5423 + L2320 + L2329）。"""
    if su != 1:
        return False, 'SMALL_US==0'
    if not (0 < m <= 511):
        return False, 'm'
    if not (64 <= n <= 2048):
        return False, 'n'
    if not (0 < k <= 64):
        return False, 'k'
    if (k & 7) != 0:
        return False, 'k%8'
    if d not in (2, 3):
        return False, 'd'
    if not (r > 0.0):
        return False, 'r'
    if r * r > 3.402823466e38:
        return False, 'r2'
    seg_b = (bx > 1) and (d == 2) and (not f16) and (by >= 1)
    if not (bx <= 1 or seg_b):
        return False, 'arm'
    if seg_b and not (2 <= bx <= 64):
        return False, 'multiB bx'
    return True, ''


GRID_M = (1, 2, 3, 7, 14, 19, 20, 21, 28, 40, 41, 44, 75, 100, 200, 320, 511, 512)
GRID_N = (63, 64, 128, 192, 448, 512, 1024, 2048, 2049)
GRID_K = (8, 16, 20, 32, 64)
GRID_D = (2, 3)
GRID_B = ((1, 1), (2, 1), (1, 2), (4, 4), (8, 1), (65, 1))


def part_a():
    print('=== A) host 成本模型：父包 vs 子包（原文抽出，同一 TU 同进程逐形状 A/B）===')
    exe, _, _ = build_hostcap()
    if exe is None:
        return
    items, meta = [], []
    for m in GRID_M:
        for n in GRID_N:
            for k in GRID_K:
                for d in GRID_D:
                    for bx, by in GRID_B:
                        for f16 in (0, 1):
                            items.append((m, n, k, d, bx, by, 6.0, 1, 0, f16, 40))
                            meta.append((m, n, k, d, bx, by, 6.0, 1, f16))
    extra = [
        (75, 448, 32, 3, 1, 1, 6.0, 1, 0),
        (75, 448, 32, 3, 1, 1, 6.0, 1, 1),
        (75, 448, 33, 3, 1, 1, 6.0, 1, 1),
        (75, 448, 32, 3, 1, 1, 0.0, 1, 0),
        (75, 448, 32, 3, 1, 1, 6.0, 0, 0),
        (600, 448, 32, 3, 1, 1, 6.0, 1, 0),
        (28, 448, 32, 2, 2, 1, 6.0, 1, 0),
        (28, 448, 32, 2, 1, 2, 6.0, 1, 1),
        (28, 448, 32, 3, 4, 1, 6.0, 1, 0),
        (28, 448, 20, 2, 2, 1, 6.0, 1, 0),
        (28, 448, 32, 2, 2, 1, 6.0, 1, 1),
        (28, 448, 8, 2, 1, 4, 6.0, 1, 1),
        (28, 448, 8, 2, 1, 4, 6.0, 1, 0),
    ]
    for it in extra:
        m, n, k, d, bx, by, r, su, f16 = it
        items.append((m, n, k, d, bx, by, r, su, 0, f16, 40))
        meta.append(it)
    got = run_cap(exe, items)
    if len(got) != len(items):
        fail('A2 输出行数 %d != 输入 %d' % (len(got), len(items)))
        return
    n_act = 0
    n_same = 0
    acts = []
    for (m, n, k, d, bx, by, r, su, f16), (c_par, c_new) in zip(meta, got):
        if c_new > c_par:
            fail('A3 cap 上升 %d->%d (m=%d n=%d k=%d d=%d bx=%d by=%d su=%d f16=%d)'
                 % (c_par, c_new, m, n, k, d, bx, by, su, f16))
        if not (1 <= c_new <= 40):
            fail('A4 cap=%d 越界 (m=%d n=%d k=%d)' % (c_new, m, n, k))
        single = (su == 1 and bx <= 1 and by <= 1 and 0 < m <= 511 and 64 <= n <= 2048
                  and 0 < k <= 64 and (k & 7) == 0 and d in (2, 3) and r > 0.0
                  and r * r <= 3.402823466e38 and min(20, (m + 1) // 2) > 1)
        if c_new == c_par:
            n_same += 1
        else:
            n_act += 1
            okc, why = kernel_thin_ok(m, n, k, d, bx, by, r, su, f16 != 0)
            if not okc:
                fail('A5 动了不在薄路径集合里的形状 (%s) m=%d n=%d k=%d d=%d bx=%d by=%d su=%d f16=%d'
                     % (why, m, n, k, d, bx, by, su, f16))
            nq_new = (m + c_new - 1) // c_new
            nq_old = (m + c_par - 1) // c_par
            if nq_new > 16:
                fail('A6 nq=%d > 16 (m=%d n=%d k=%d cap=%d)' % (nq_new, m, n, k, c_new))
            if (nq_new + 1) * k > 1024:
                fail('A7 (nq+1)*k=%d > 1024 (m=%d n=%d k=%d cap=%d)'
                     % ((nq_new + 1) * k, m, n, k, c_new))
            if nq_new < nq_old:
                fail('A8 每核查询数反而下降 %d->%d (m=%d cap %d->%d)'
                     % (nq_old, nq_new, m, c_par, c_new))
            if single:
                fail('A9 c1/c7 那一类（单批 ∧ 单 y 批）被动了 %d->%d (m=%d n=%d k=%d d=%d)'
                     % (c_par, c_new, m, n, k, d))
            acts.append((m, n, k, d, bx, by, f16, c_par, c_new, nq_old, nq_new))
    print('  A) 扫描 %d 个形状：%d 个逐位相同、%d 个产生动作（违例见下方 FAIL）'
          % (len(items), n_same, n_act))
    d_ = dict(zip(meta, got))
    key1 = (75, 448, 32, 3, 1, 1, 6.0, 1, 0)
    key7 = (75, 448, 32, 3, 1, 1, 6.0, 1, 1)
    for key, nm in ((key1, 'c1'), (key7, 'c7')):
        par, new = d_[key]
        print('  A) %s 真形状 (m=75 n=448 k=32 d=3 bx=1 by=1) 父 %d 核 / 子 %d 核' % (nm, par, new))
        if not (par == new == 11):
            fail('A10 %s 的核数变了（父 %d 子 %d，应为 11/11）' % (nm, par, new))
    print('  A) 关键形状逐条（父核数 -> 子核数；nq = 每核查询数）：')
    KEY = [
        ('c1 真 shapes', (75, 448, 32, 3, 1, 1, 6.0, 1, 0)),
        ('c7 真 shapes', (75, 448, 32, 3, 1, 1, 6.0, 1, 1)),
        ('c2 估 m28 n448', (28, 448, 32, 2, 2, 1, 6.0, 1, 0)),
        ('c2 估 m44 n448', (44, 448, 32, 2, 2, 1, 6.0, 1, 0)),
        ('c2 估 m28 n1024', (28, 1024, 32, 2, 2, 1, 6.0, 1, 0)),
        ('c2 估 m28 n64', (28, 64, 32, 2, 2, 1, 6.0, 1, 0)),
        ('c2 估 m21 n448', (21, 448, 32, 2, 2, 1, 6.0, 1, 0)),
        ('c8 估 m28 by2', (28, 448, 32, 2, 1, 2, 6.0, 1, 1)),
        ('c8 估 m44 by2', (44, 448, 32, 2, 1, 2, 6.0, 1, 1)),
        ('c8 估 m28 by4 k8', (28, 448, 8, 2, 1, 4, 6.0, 1, 1)),
        ('control 单批 m28', (28, 448, 32, 2, 1, 1, 6.0, 1, 0)),
        ('control ms 档', (75, 448, 32, 3, 1, 1, 6.0, 0, 0)),
        ('control m512', (512, 448, 32, 3, 1, 1, 6.0, 1, 0)),
        ('control n2049', (28, 2049, 32, 2, 2, 1, 6.0, 1, 0)),
    ]
    for nm, it in KEY:
        par, new = d_[it]
        m, n, k, d, bx, by, r, su, f16 = it
        nqo = (m + par - 1) // par if par > 0 else 0
        nqn = (m + new - 1) // new if new > 0 else 0
        print('     %-18s m=%-3d n=%-4d k=%-2d d=%d bx=%-2d by=%-2d %s  父 %2d 核(nq %d) -> 子 %2d 核(nq %d)  %s'
              % (nm, m, n, k, d, bx, by, 'f16' if f16 else 'f32', par, nqo, new, nqn,
                 '动了' if par != new else '未动'))
    print('  A) 必须**不**动的反例：')
    for it, nm in (((28, 448, 32, 3, 4, 1, 6.0, 1, 0), 'D=3 多批'),
                   ((28, 448, 20, 2, 2, 1, 6.0, 1, 0), 'k%8!=0 多批'),
                   ((28, 448, 32, 2, 2, 1, 6.0, 1, 1), 'fp16 多批'),
                   ((28, 448, 32, 2, 65, 1, 6.0, 1, 0), 'bx>64'),
                   ((512, 448, 32, 2, 2, 1, 6.0, 1, 0), 'm>511'),
                   ((28, 63, 32, 2, 2, 1, 6.0, 1, 0), 'n<64')):
        par, new = d_[it]
        print('     %-16s 父 %2d / 子 %2d  %s'
              % (nm, par, new, 'OK(未动)' if par == new else 'MISS**'))
        if par != new:
            fail('A11 反例 %s 被动了 %d->%d' % (nm, par, new))
    print('  A) 动作条数 %d / 扫描 %d（其余逐位相同）' % (n_act, len(items)))
    return acts


# ---------------------------------------------------------------- B/C) kernel 侧
def part_bc(acts):
    import importlib.util
    spec = importlib.util.spec_from_file_location('h2119', os.path.join(VER, 'harness.py'))
    H = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(H)
    print('')
    print('=== B/C) kernel 侧：模型选出的核数上「每核 ok=1 + Σnq==m + 逐字节对拍」===')
    h = H.H()
    print('  编译 OK（私有驱动 = 判题入口同一套分段 + 同一条 segRot）')
    CASES = [
        ('c1-real   ', 448, 75, 3, 32, 'f32', 1, 1, 0),
        ('c7-real   ', 448, 75, 3, 32, 'f16', 1, 1, 0),
        ('c2-m28-bx2', 448, 28, 2, 32, 'f32', 2, 1, 1),
        ('c2-m44-bx4', 448, 44, 2, 8, 'f32', 4, 4, 1),
        ('c2-m28-bx8', 1024, 28, 2, 8, 'f32', 8, 1, 1),
        ('c8-m28-by2', 448, 28, 2, 32, 'f16', 1, 2, 0),
        ('c8-m44-by2', 448, 44, 2, 8, 'f16', 1, 2, 0),
    ]
    nrun = 0
    for name, n, m, d, k, dt, bx, by, rot in CASES:
        f16 = (dt == 'f16')
        c = H.case_of(name.strip(), n, m, d, k, 6.0, dtype=dt, seed=11, bx=bx, by=by)
        g = H.golden(c)
        bns = [1, 20]
        for a in acts:
            if (a[0], a[1], a[2], a[3], a[4], a[5]) == (m, n, k, d, bx, by) \
               and (a[6] != 0) == f16:
                bns += [a[7], a[8]]
        seen = []
        for b in bns:
            if b not in seen and 1 <= b <= max(m, 1):
                seen.append(b)
        for bn in seen:
            toks, err, stat, probe = h.run(c, bn=bn, rot=rot)
            nrun += 1
            if toks is None:
                fail('B1 %s bn=%d 崩溃：%s' % (name, bn, (err or '')[-300:]))
                continue
            bad, first = H.cmp_tokens(toks, g)
            nfb = [b for b in stat['bids'] if b[1] == 0]
            nok = [b for b in stat['bids'] if b[1] == 1]
            nz = [b for b in stat['bids'] if b[1] == 2]
            sm = stat['sum'] or {}
            nqsum = sm.get('nq', -1)
            nqmax = max([b[2] for b in stat['bids']] or [0])
            line = '  %s bn=%-2d 核 %d(ok=1 %d / 零槽 %d / 回退 %d) nq_max=%d Σnq=%d/%d' % (
                name, bn, len(stat['bids']), len(nok), len(nz), len(nfb), nqmax, nqsum, m)
            if bad != 0:
                fail('B2 %s bn=%d 与 golden 不符 cmp=%d first=%d' % (name, bn, bad, first))
            if nqsum != m:
                fail('B3 %s bn=%d Σnq=%d != m=%d（每核窗口没覆盖全部查询）'
                     % (name, bn, nqsum, m))
            # 判据：nq_max>16 时 kernel 的 nq<=16 闸**必须**打回（那是闸在工作，不是缺陷）；
            # nq_max<=16 时**一个核都不许回退**（回退=降 B 之后薄路径保不住 ⇒ 本包收益归零）。
            if nqmax > 16:
                line += '  [闸 nq>16] 回退 %d 核  %s' % (
                    len(nfb), 'OK' if len(nfb) == len(stat['bids']) else 'MISS **')
                if len(nfb) != len(stat['bids']):
                    fail('B6 %s bn=%d nq=%d>16 却仍有核进薄路径' % (name, bn, nqmax))
            elif nfb:
                line += '  ** 回退 %d 核 **' % len(nfb)
                fail('B5 %s bn=%d nq=%d<=16 但有 %d 个核回退薄路径（降 B 得不偿失）'
                     % (name, bn, nqmax, len(nfb)))
            else:
                line += '  [全核薄路径] OK'
            if rot and probe is not None:
                line += '  multiB enter=%d seg=%d rot=%d q=%d' % (
                    probe.get('enter', -1), probe.get('seg', -1),
                    probe.get('rot', -1), probe.get('q', -1))
            print(line)
            if rot and bx > 1:
                toks0, err0, stat0, _ = h.run(c, bn=bn, rot=0)
                nrun += 1
                b0, _ = H.cmp_tokens(toks0, g)
                if b0 != 0:
                    fail('C1 %s bn=%d rot=0 父包 arm 与 golden 不符 cmp=%d' % (name, bn, b0))
                dnm, fst = H.cmp_out(toks, toks0)
                if dnm != 0:
                    fail('C2 %s bn=%d multiB 与父包 arm 输出不一致 diff=%d first=%d'
                         % (name, bn, dnm, fst))
                else:
                    print('       C) rot=1 vs rot=0 逐元素相同（%d 令牌）' % len(toks))
    print('  B/C 共跑 %d 次（含 A/B 各一遍）' % nrun)


# ------------------------------------------------------- D) 继承的 29 用例矩阵
# 背景（本机实测，父包同样成立）：_suite_vec / _suite_cells / _suite_seg 的 **B 列（向量臂）在本机编不过**，
# 各 31 条 error：共享 shim（build/research/2dtile/shim*.h，冻结区）缺 MTE2_S / MrgSortSrcList / 一个
# Cast 重载。父包 v2116-t29-combo 的读数是**逐字同一组 31 条** ⇒ 与本包无关，是整个 v2116 血统的既存缺口。
# ⇒ 本包 kernel 与父包逐字节相同，但那 29+8+13 个用例的**向量臂**至今一次都没在本机跑过。
# 这一段用**唯一能编过的向量臂驱动**（build/v2120_verify_us4/，即判题入口那条薄路径）把 _suite_vec 的
# 29 条矩阵重跑一遍，至少保证"本机语义门禁"这件事不再有缺口。
MATRIX = [
    ('n256-d2-k8', 256, 33, 2, 8, 6.0, 'f32', False, False, 400),
    ('n257-d3-k32', 257, 97, 3, 32, 6.0, 'f32', False, False, 400),
    ('n1025-d2-k8', 1025, 33, 2, 8, 6.0, 'f32', False, False, 400),
    ('n1025-d3-k8', 1025, 33, 3, 8, 6.0, 'f32', False, False, 400),
    ('n1025-d3-f16-k32', 1025, 97, 3, 32, 6.0, 'f16', False, False, 400),
    ('n2048-d2-k8', 2048, 33, 2, 8, 6.0, 'f32', False, False, 400),
    ('n2049-d2-k16', 2049, 33, 2, 16, 6.0, 'f32', False, False, 400),
    ('n4097-d2-k8', 4097, 40, 2, 8, 6.0, 'f32', False, False, 400),
    ('n4097-d3-k8', 4097, 40, 3, 8, 6.0, 'f32', False, False, 400),
    ('n4097-d2-f16-k8', 4097, 40, 2, 8, 6.0, 'f16', False, False, 400),
    ('n4097-d3-k64', 4097, 40, 3, 64, 6.0, 'f32', False, False, 400),
    ('n16385-d2-k32', 16385, 33, 2, 32, 6.0, 'f32', False, False, 400),
    ('dense-d2-n4097', 4097, 33, 2, 8, 2.0, 'f32', False, False, 4),
    ('dense-d3-n1025', 1025, 97, 3, 8, 2.0, 'f32', False, False, 4),
    ('dense-f16-d2-n4097', 4097, 33, 2, 8, 2.0, 'f16', False, False, 4),
    ('fullk8-d2-n4097', 4097, 4097, 2, 8, 100.0, 'f32', False, True, 4),
    ('fullk64-d3-n1025', 1025, 1025, 3, 64, 100.0, 'f32', False, True, 4),
    ('r0-d2-n4097', 4097, 40, 2, 8, 0.0, 'f32', False, False, 400),
    ('r0-d3-n1025', 1025, 97, 3, 8, 0.0, 'f32', False, False, 400),
    ('ign-d2-n1025', 1025, 1025, 2, 16, 6.0, 'f32', True, True, 400),
    ('ign-d3-n1025-f16', 1025, 1025, 3, 8, 6.0, 'f16', True, True, 400),
    ('f16-d3-n4097-k32', 4097, 97, 3, 32, 6.0, 'f16', False, False, 400),
    ('f16-d2-n2049-k4', 2049, 33, 2, 4, 6.0, 'f16', False, False, 400),
    ('sparse-k64-d2-n2049', 2049, 33, 2, 64, 6.0, 'f32', False, False, 400),
    ('sparse-k128-d2-n2049', 2049, 33, 2, 128, 6.0, 'f32', False, False, 400),
    ('m75-k64-d2-n256', 256, 75, 2, 64, 6.0, 'f32', False, False, 400),
    ('m75-k128-d2-n256', 256, 75, 2, 128, 6.0, 'f32', False, False, 400),
    ('packmix-d2-n4097', 4097, 33, 2, 16, 6.0, 'f32', False, False, 200),
    ('packofl-d2-n4097', 4097, 33, 2, 16, 6.0, 'f32', False, False, 100),
]


def part_d():
    import importlib.util
    import zlib
    spec = importlib.util.spec_from_file_location('h2119d', os.path.join(VER, 'harness.py'))
    H = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(H)
    print('')
    print('=== D) _suite_vec 的 29 用例矩阵，改走**能编过的向量臂驱动**（父包同族三套门禁的 B 列在本机编不过）===')
    h = H.H(tag='v2119d')
    print('  编译 OK')
    npass = nfail = 0
    nfall = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in MATRIX:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        c = H.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed, same=same, half=half)
        g = H.golden(c)
        line = '  %-22s ' % name
        for bn in (1, 7):
            toks, err, stat, _ = h.run(c, bn=bn, rot=0)
            if toks is None:
                fail('D1 %s bn=%d 崩溃：%s' % (name, bn, (err or '')[-200:]))
                line += ' bn%d=CRASH' % bn
                nfail += 1
                continue
            bad, first = H.cmp_tokens(toks, g)
            nfb = len([b for b in stat['bids'] if b[1] == 0])
            nok = len([b for b in stat['bids'] if b[1] == 1])
            sm = stat['sum'] or {}
            if bad != 0:
                fail('D2 %s bn=%d 与 golden 不符 cmp=%d first=%d' % (name, bn, bad, first))
                nfail += 1
            elif sm.get('nq', -1) != m:
                fail('D3 %s bn=%d Σnq=%d != m=%d' % (name, bn, sm.get('nq', -1), m))
                nfail += 1
            else:
                npass += 1
            nfall += nfb
            line += ' bn%d[ok=%d/回退=%d]' % (bn, nok, nfb)
        print(line)
    print('  D) 29 用例 × 2 档 = 58 次：PASS %d / FAIL %d（回退到厚路径的核数合计 %d）'
          % (npass, nfail, nfall))


def main():
    acts = part_a()
    if acts is None:
        acts = []
    try:
        part_bc(acts)
    except SystemExit as e:
        fail('B0 %s' % e)
    try:
        part_d()
    except SystemExit as e:
        fail('D0 %s' % e)
    print('')
    if FAIL:
        print('RESULT: FAIL (%d)' % len(FAIL))
        for f in FAIL[:24]:
            print('   - ' + f)
        return 1
    print('RESULT: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
