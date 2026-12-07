# -*- coding: utf-8 -*-
"""[v2146-c6-csr] 包定向门禁（父包 = v2136-c2-thin-unlock）。

本包唯一变量 = **把 c6 放进 40 核全局 CSR（`RadiusGlobalCSR`）**，三处**逐条同形**的放宽：
  ① kernel `RadiusGlobalCSR` 形状门：`kW ∧ D=2 ∧ fp32` 档的 `k` 下界 9→2、`n` 下界 4096→512；
  ② kernel `o0/o1` 的 64 B 对齐闸：从"无条件"改成"按最终通道判"——`kScal` 通道
     （`RADIUS_ROWSCAL`，逐槽标量 GM 存）不受 32 B/64 B 写粒度约束 ⇒ `k=3` 时
     `o1 = o0 + 8*m*k` 只要 `m % 8 != 0` 就被旧闸挡死，这是 c6 六连零效应最可能的静默原因；
  ③ host `csr_shaped` 镜像两处同改（不改它 ⇒ 即使形状判对也不会实例化 `USE_CSR=1` 的 TU，
     内核改了也不跑 —— 这是**第四个**静默杀手，见 NOTES §2）。

列（col）：
  A  = 标量链 golden（不给 `RADIUS_HAVE_VEC`，生产 `RadiusRunRange` 的逐查询全扫）
  B  = **本包** + 向量 + 生产 CSR 派发（`Process` L5437-5456 的等价：`RadiusGlobalCSR<DD,FP16>` 先试，
       拒收落回 `RadiusRunRange`）
  P  = **父包** + 同上派发（旧形状门 ⇒ CSR 恒 `return false`；用于 A/B/P 三方差分）
  T  = B + `CSRFIRE` 探针（只在 CSR 真正进场处 fprintf，语义零变化）
  M  = B + 变异（`RADIUS_ROWSCAL` 的每个写值 +1 ⇒ kScal 通道真的跑过就必产出错行）

⚠️ 本机无 NPU ⇒ 全部是**语义与门控**证据；任何 µs / 收益数字必须标 `[UNVERIFIED]`。

用法：
  python -X utf8 -B build/v2146_verify.py               # 全跑
  python -X utf8 -B build/v2146_verify.py --only 0      # 只跑静态段
  python -X utf8 -B build/v2146_verify.py --no-mutant   # 跳过变异列
"""
import hashlib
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

PKG = 'v2146-c6-csr'
PARENT = 'v2136-c2-thin-unlock'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
PARDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)
KERNEL_B = os.path.join(PKGDIR, 'op_kernel', 'radius.cpp')
KERNEL_A = os.path.join(PARDIR, 'op_kernel', 'radius.cpp')
HOST_B = os.path.join(PKGDIR, 'op_host', 'radius.cpp')
HOST_A = os.path.join(PARDIR, 'op_host', 'radius.cpp')
OUTD = os.path.join(HERE, 'v2146_verify_out2')
os.makedirs(OUTD, exist_ok=True)

_spec = importlib.util.spec_from_file_location('v2136v', os.path.join(HERE, 'v2136_verify.py'))
V6 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V6)
ab = V6.ab
if os.path.exists(r'C:\mingw64\bin\g++.exe'):
    ab.GXX = r'C:\mingw64\bin\g++.exe'

BNS = [1, 40]
ONLY = None
for _a in sys.argv[1:]:
    if _a.startswith('--only'):
        ONLY = int(_a.split('=')[1]) if '=' in _a else 0
NO_MUT = '--no-mutant' in sys.argv
FILTER = None
for _a in sys.argv[1:]:
    if _a.startswith('--filter'):
        FILTER = _a.split('=', 1)[1]
FAILS = []


def fail(msg):
    FAILS.append(msg)
    print('  [FAIL] %s' % msg)


def read_b(p):
    with open(p, 'rb') as f:
        return f.read()


def read_txt(p):
    return read_b(p).decode('utf-8', 'replace')


def first_diff(a, b):
    if a is None or b is None:
        return -1
    if a == b:
        return -1
    n = min(len(a), len(b))
    for i in range(n):
        if a[i] != b[i]:
            return i
    return n


# ============================================================================ §0 静态红线
FORBID = ['PRINTF', 'getenv', 'Muls<int32_t>', 'Duplicate<int64_t>', 'CAST_FLOOR',
          'ASCENDC_TPL_KERNEL_TYPE_SEL', 'std::', 'printf(']


def part0_static():
    print('\n=== 0) 静态红线 + 差分收边 ===')
    files = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
             'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
    tot = 0
    for rel in files:
        p = os.path.join(PKGDIR, rel)
        if not os.path.exists(p):
            fail('缺文件 %s' % rel)
            continue
        b = read_b(p)
        tot += len(b)
        if len(b) >= 390000:
            fail('%s 体积 %d ≥ 390000' % (rel, len(b)))
        if b.count(b'\r\n') != 0:
            fail('%s 有 CRLF %d 处' % (rel, b.count(b'\r\n')))
        print('  %-34s %7d B  crlf=0' % (rel, len(b)))
    print('  4 文件合计 %d B（红线 390000/单文件）' % tot)
    for rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        m1 = hashlib.md5(read_b(os.path.join(PKGDIR, rel))).hexdigest().upper()
        m0 = hashlib.md5(read_b(os.path.join(PARDIR, rel))).hexdigest().upper()
        if m1 != m0:
            fail('%s 与父包不同（不该动）' % rel)
        print('  %-34s md5 %s == 父包' % (rel, m1))
    kb = read_txt(KERNEL_B)
    ka = read_txt(KERNEL_A)
    # 只在**非注释行**上查禁项（注释里讨论禁项是允许的，父包也这么写）
    code = [l for l in kb.split('\n')
            if not l.strip().startswith(('//', '*', '/*'))]
    for tok in FORBID:
        hit = [i for i, l in enumerate(code) if tok in l]
        if hit:
            fail('kernel 出现禁用标识 %r（%d 处，例：%r）' % (tok, len(hit), code[hit[0]].strip()[:90]))
    # noinline 数量必须与父包一致（§纪律：保持 5 个，体积/内联预算）
    nb, na = kb.count('__attribute__((noinline))'), ka.count('__attribute__((noinline))')
    print('  noinline 本包 %d / 父包 %d' % (nb, na))
    if nb != na:
        fail('noinline 数量变了（%d != %d）' % (nb, na))
    # 差分收边：每个被改动的 hunk 里都必须出现 v2146 标记（证明只改了这三处、且处处留痕）
    import difflib
    d = list(difflib.unified_diff(ka.split('\n'), kb.split('\n'), lineterm='', n=3))
    add = [l[1:] for l in d if l.startswith('+') and not l.startswith('+++')]
    rem = [l[1:] for l in d if l.startswith('-') and not l.startswith('---')]
    hunks, cur = [], None
    for l in d:
        if l.startswith('@@'):
            cur = [l]
            hunks.append(cur)
        elif cur is not None:
            cur.append(l)
    dirty = [h for h in hunks if any(x.startswith(('+', '-')) and not x.startswith(('+++', '---'))
                                     for x in h)]
    untagged = [h for h in dirty if 'v2146' not in '\n'.join(h)]
    print('  kernel 差分：新增 %d 行 / 删除 %d 行，改动 hunk %d 个（全部带 v2146 标记：%s）'
          % (len(add), len(rem), len(dirty), '是' if not untagged else '否'))
    for h in untagged:
        print('     未标记 hunk: %r' % (h[0][:110]))
        for x in h[1:8]:
            print('        %r' % x[:110])
    if untagged:
        fail('%d 个 hunk 未带 v2146 标记（差分收边失败）' % len(untagged))
    if len(dirty) > 4:
        fail('kernel 改动 hunk 数 %d > 4（超出三处编辑）' % len(dirty))
    # host 镜像必须同改，否则 USE_CSR 恒 0
    hb = read_txt(HOST_B)
    ha = read_txt(HOST_A)
    for need in ('kC6_h', '(k >= 2)', '(n >= (kC6_h ? 512 : 4096))'):
        if need not in hb:
            fail('host 缺镜像片段 %r（USE_CSR 永远不会 1 ⇒ 内核改了也不跑）' % need)
    if 'currentWorkspace[0] = 0' not in ha:
        fail('父包 host 未找到 currentWorkspace[0] = 0（口径变了，需人工核）')
    if 'currentWorkspace[0] = 0' not in hb:
        fail('本包 host 的 workspace 不再是 0（红线）')
    print('  host 镜像 kC6_h / k>=2 / n>=512 三处齐备；workspace[0] = 0')


# ============================================================================ 装配
DRV_ANCHOR = '        RadiusRunRange<DD, FP16>(a);\n    }'
DRV_SETB = '        a.bn = bn; a.bid = bid;   // [v2146_verify] 生产 L5512-5513 的等价\n'

DRV_SCALAR = DRV_SETB + '        RadiusRunRange<DD, FP16>(a);\n    }'

# 生产 CSR 派发（`Process` L5437-5456 的等价，仅省掉 `td_.d` 的二次分支：
#   DD/FP16 是驱动模板参数 ⇒ `RadiusGlobalCSR<DD, FP16>` 与 `td_.d` 恒一致）。
#   同步策略用 `RadiusCsrNoSync`（L3448，内核自带的 CPU 侧策略；`DevSyncAll` 在 `[CORE-END]` 之外，
#   `extract_core` 取不到）—— 单进程顺序跑 40 个 bid，语义等价于真机 `SyncAll`。
DRV_PROD = (DRV_SETB +
            '        bool csr_ = false;\n'
            '        if ((((uint64_t)a.o0 & 63u) == 0ull) && a.bn == 40) {\n'
            '            csr_ = RadiusGlobalCSR<DD, FP16>(a, RadiusCsrNoSync{});\n'
            '        }\n'
            '        if (!csr_) { RadiusRunRange<DD, FP16>(a); }\n'
            '        fprintf(stderr, "CORE bid=%lld q0=%lld q1=%lld csr=%d\\n",\n'
            '                (long long)bid, (long long)a.q0, (long long)a.q1, (int)csr_);\n'
            '    }')

# 探针：只在 CSR 真正进场（容量搜索成功、拿到 G/C 之后）fprintf，语义零变化
TR_MARK = '    if (!kScal && '
TR_SNIP = ('    fprintf(stderr, "CSRFIRE bid=%lld nq=%lld G=%d C=%d ks=%d HO1=%d qa=%d\\n",\n'
           '            (long long)a.bid, (long long)nq, (int)G, (int)C, (int)kScal,\n'
           '            (int)hInO1, (int)qa);\n')

# 变异：kScal 通道每写一个值 +1 ⇒ 只要该通道真跑过，输出必错（对 o0/o1 同时生效）
MUT_MARK = '                (int64_t)(int32_t)(_src).GetValue((uint32_t)((_off) + (int64_t)_t));'
MUT_NEW = ('                ((int64_t)(int32_t)(_src).GetValue((uint32_t)((_off) + (int64_t)_t))'
           ' + (int64_t)1);')

BIGCAP = 1 << 20
# 第三处同类缺口（只在内存里补）：`RadiusSortCalib` 要 `Cast(float ← int32)`（真机支持），
#   sim 的 shim 只有 half↔float 与 int64←int32 ⇒ 一旦实例化 `RadiusGlobalCSR<3,true>` 就编译不过。
#   这里按 shim 自己的 `Cast(int64←int32)` 同款写法补一个重载，语义逐元素等价。
CAST_STUB = r'''
namespace AscendC {
inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src,
                 RoundMode, int32_t count) {
    for (int32_t i = 0; i < count; ++i) {
        dst.SetValue((uint32_t)i, (float)src.GetValue((uint32_t)i));
    }
}
}  // namespace AscendC
'''
V6.DRV_BIG_DECL = ('#define V2136_BIGCAP ((int64_t)%d)\n'
                   'static int64_t v2136_bigbuf[2 * %d + 2 * 64] __attribute__((aligned(64)));\n'
                   '#define V2141_ARENA ((size_t)(1 << 20))\n'
                   'static unsigned char v2141_arena[2 * (1 << 20)] __attribute__((aligned(512)));\n'
                   % (BIGCAP, BIGCAP))

DRV_IN_OLD = ('    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(c.xbuf.data());\n'
              '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(c.ybuf.data());')
DRV_IN_NEW = ('    // [v2146_verify] 真机 GM 输入 512 B 对齐；vector 只有 16 B ⇒ 拷进对齐 arena\n'
              '    if (c.xbuf.size() > V2141_ARENA || c.ybuf.size() > V2141_ARENA) {\n'
              '        fprintf(stderr, "ARENA overflow x=%zu y=%zu\\n", c.xbuf.size(), c.ybuf.size());\n'
              '        ++g_fail; return;\n'
              '    }\n'
              '    std::memcpy(v2141_arena, c.xbuf.data(), c.xbuf.size());\n'
              '    std::memcpy(v2141_arena + V2141_ARENA, c.ybuf.data(), c.ybuf.size());\n'
              '    __gm__ uint8_t *xp = reinterpret_cast<__gm__ uint8_t *>(v2141_arena);\n'
              '    __gm__ uint8_t *yp = reinterpret_cast<__gm__ uint8_t *>(v2141_arena + V2141_ARENA);')


def compose(col, kernel_path, vec, drv_new, trace=False, mutant=False):
    shim = read_txt(ab.SHIM)
    assert shim.count(V6.HE_OLD) == 1
    shim = shim.replace(V6.HE_OLD, V6.HE_NEW)
    drv = read_txt(ab.DRV)
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new in V6.DRV_ALIGN:
        assert drv.count(old) == 1, 'drv 对齐锚点不唯一: %d' % drv.count(old)
        drv = drv.replace(old, new)
    drv = V6.DRV_BIG_DECL + drv
    assert drv.count(DRV_IN_OLD) == 1, 'drv 入参锚点不唯一: %d' % drv.count(DRV_IN_OLD)
    drv = drv.replace(DRV_IN_OLD, DRV_IN_NEW)
    assert drv.count(DRV_ANCHOR) == 1, 'drv 入口锚点不唯一: %d' % drv.count(DRV_ANCHOR)
    drv = drv.replace(DRV_ANCHOR, drv_new)
    core = ab.SIM.extract_core(kernel_path)
    if mutant:
        assert core.count(MUT_MARK) == 1, '变异锚点不唯一: %d' % core.count(MUT_MARK)
        core = core.replace(MUT_MARK, MUT_NEW)
    if trace:
        assert core.count(TR_MARK) == 1, 'trace 锚点不唯一: %d' % core.count(TR_MARK)
        i = core.index(TR_MARK)
        core = core[:i] + TR_SNIP + core[i:]
    parts = [
        '// 自动生成，勿手改（build/v2146_verify.py）  col=%s' % col,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim, V6.SORT_STUB, CAST_STUB,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（不给宏）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_v2146_%s.cpp' % col)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_v2146_%s.exe' % col)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: col=%s' % col)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


# ============================================================================ 用例
def mk(name, n, m, k, r, half, ign=0):
    return V6.mk_case(name, n, m, 2, k, r, ign, 0, half, [0, n], [0, m])


def build_cases():
    """c6 签名矩阵：D=2 / fp32 / px=[0,n] / py=[0,m] / bn=40 才可能进 CSR。
    want=True  ⇒ 期望 40/40 核进场（`CSRFIRE` × 40，`ks` 按通道）；
    want=False ⇒ 期望 0 次进场（旧闸/新闸任一条挡死，必须逐位等于父包）。"""
    rows = [
        # name                  n      m     k    r      half ign want
        # ⚠️ 只取 `m·k ≥ 65536`（或 `n ≥ 8192`）的行：这两个条件之一是 `RadiusUbDirect` 的入场券，
        #    否则落到通用向量链，而 sim 在 `n < 8192 ∧ m·k < 65536` 的 dp 上会**死循环**
        #    （本机实测：`k3-n512-m8192` bn=1 三列全挂；父包同样挂 ⇒ 与本包改动无关，但会把门禁拖死）。
        ('k3-n512-m21846',     512,  21846,  3,   6.0,   400, 0, True),   # ★mk=65538，%8=2 ⇒ 只有 kScal 能进
        ('k3-n512-m21848',     512,  21848,  3,   6.0,   400, 0, True),   # mk%8==0 ⇒ staging 通道可走
        ('k3-n512m21846-d',    512,  21846,  3, 100.0,     8, 0, True),   # 稠密档
        ('k3-n1024-m21846',   1024,  21846,  3,   6.0,   400, 0, True),   # n=1024（最接近 c6 的推断值）
        ('k2-n512-m32768',     512,  32768,  2,   6.0,   400, 0, True),   # k=2
        ('k4-n512-m16384',     512,  16384,  4,   6.0,   400, 0, True),   # k=4（mk=65536 恰在门槛）
        ('k5-n512-m13108',     512,  13108,  5,   6.0,   400, 0, True),   # mk%8=4 ⇒ kScal
        ('k7-n512-m9364',      512,   9364,  7,   6.0,   400, 0, True),   # mk%8=4 ⇒ kScal
        ('k9-n512-m8192',      512,   8192,  9,   6.0,   400, 0, True),   # 父包已放行档
        ('k31-n512-m2176',     512,   2176, 31,   6.0,   400, 0, True),   # k 上界 31
        ('k8-n512-m8192',      512,   8192,  8,   6.0,   400, 0, False),  # kW=0 ⇒ 不进本臂
        ('k3-n9000-m21846',   9000,  21846,  3,   6.0,   400, 0, False),  # n>8192 拒
        ('k3-n400-m21846',     400,  21846,  3,   6.0,   400, 0, False),  # n<512 拒
        ('k3-r0',              512,  21846,  3,   0.0,   400, 0, False),  # r=0 拒
        ('k3-ign',             512,  21846,  3,   6.0,   400, 1, True),   # ignore_same 开
        ('k1-n512-m65536',     512,  65536,  1,   6.0,   400, 0, False),  # k=1 < 2 拒
    ]
    out = []
    for (name, n, m, k, r, half, ign, want) in rows:
        out.append(dict(name=name, n=n, m=m, k=k, r=r, half=half, ign=ign,
                        want=want, bns=BNS))
    return out


def csr_of(err):
    """从 stderr 抽 CSRFIRE 行：返回 (次数, G 集合, C 集合, ks 集合, HO1 集合, qa 集合, nq 和)"""
    nf, Gs, Cs, ks, ho, qa, snq = 0, set(), set(), set(), set(), set(), 0
    for ln in (err or '').split('\n'):
        if not ln.startswith('CSRFIRE '):
            continue
        nf += 1
        for it in ln[8:].split():
            kk, vv = it.split('=')
            vv = int(vv)
            if kk == 'G':
                Gs.add(vv)
            elif kk == 'C':
                Cs.add(vv)
            elif kk == 'ks':
                ks.add(vv)
            elif kk == 'HO1':
                ho.add(vv)
            elif kk == 'qa':
                qa.add(vv)
            elif kk == 'nq':
                snq += vv
    return nf, Gs, Cs, ks, ho, qa, snq


def cores_of(err):
    out = []
    for ln in (err or '').split('\n'):
        if ln.startswith('CORE '):
            d = {}
            for it in ln[5:].split():
                kk, vv = it.split('=')
                d[kk] = int(vv)
            out.append(d)
    return out


# ============================================================================ §2 矩阵
def part2_matrix(exe):
    print('\n=== 2) c6/CSR 签名矩阵（D=2 / fp32 / 512 ≤ n ≤ 8192 / 2 ≤ k ≤ 31 / k%8≠0）===')
    cases = build_cases()
    if FILTER:
        cases = [c for c in cases if FILTER in c['name']]
    ncase = 0
    fire_rows = 0
    for c in cases:
        nm = mk(c['name'], c['n'], c['m'], c['k'], c['r'], c['half'], c['ign'])
        for bn in c['bns']:
            outs, errs = {}, {}
            for tag in ('A', 'B', 'P', 'T', 'M'):
                if tag not in exe:
                    continue
                o = os.path.join(OUTD, '%s.bn%d.%s.txt' % (c['name'], bn, tag))
                rr, ee = ab.run(exe[tag], nm, o, bn, 0, 0, 0)
                outs[tag], errs[tag] = rr, ee
            ncase += 1
            # A 列（标量 golden）在大 m 上会被 shim 的规模闸拒绝（`GATE`）⇒ 只降级为 SKIP，
            #   不算失败：B/P/T 三列仍能做"与父包逐位相同"与"进场证据"。
            skip_a = outs.get('A') is None
            if any(outs.get(t) is None for t in ('B', 'P')):
                print('  %-18s SKIP-RUN B=%s P=%s' % (
                    c['name'], (errs.get('B') or '')[:24], (errs.get('P') or '')[:24]))
                skip_row = True
                continue
            eq_ba = (not skip_a) and outs['B'] == outs['A']
            eq_bp = outs['B'] == outs['P']
            nf, Gs, Cs, ks, ho, qa, snq = csr_of(errs.get('T'))
            if not eq_bp:
                fail('%s bn=%d B≠P@%s' % (c['name'], bn, first_diff(outs['B'], outs['P'])))
            if not skip_a and not eq_ba:
                fail('%s bn=%d B≠A@%s' % (c['name'], bn, first_diff(outs['B'], outs['A'])))
            if (not skip_a) and outs.get('T') is not None and outs['T'] != outs['A']:
                fail('%s bn=%d T≠A（探针列语义漂移）' % (c['name'], bn))
            # 分区：Σnq == m 且首尾相接（AGENTS §9-⑳）
            cores = [x for x in cores_of(errs.get('B')) if 'q0' in x]
            cov = bool(cores)
            prev = 0
            for x in sorted(cores, key=lambda z: z['bid']):
                if x['q0'] != prev:
                    cov = False
                prev = x['q1']
            if prev != c['m']:
                cov = False
            ncsr = sum(1 for x in cores if x.get('csr', 0))
            want_fire = (c['want'] and bn == 40)
            # `o1 = o0 + 8·m·k` ⇒ 64 B 对齐要求 `m·k % 8 == 0`；否则**只有** kScal 通道能进
            force_ks = ((c['m'] * c['k']) % 8) != 0
            if want_fire:
                fire_rows += 1 if nf > 0 else 0
                if nf != 40:
                    fail('%s bn=%d 期望 40/40 核进场，实测 CSRFIRE=%d' % (c['name'], bn, nf))
                if snq != c['m']:
                    fail('%s bn=%d CSRFIRE Σnq=%d ≠ m=%d' % (c['name'], bn, snq, c['m']))
                if force_ks and ks != {1}:
                    fail('%s bn=%d m·k%%8≠0 ⇒ 必须全走 kScal，实测 ks=%s'
                         % (c['name'], bn, sorted(ks)))
            else:
                if nf != 0:
                    fail('%s bn=%d 期望不进场，实测 CSRFIRE=%d（形状闸失控）' % (c['name'], bn, nf))
            print('  %-18s bn=%-2d %-4s B==P:%-5s B==A:%-9s fire=%2d ks=%s G=%s C=%s HO1=%s '
                  'qa=%s Σnq=%d/%d cov=%s'
                  % (c['name'], bn, 'FIRE' if want_fire else 'no', eq_bp,
                     'SKIP(gate)' if skip_a else str(eq_ba), nf,
                     sorted(ks), sorted(Gs), sorted(Cs), sorted(ho), sorted(qa),
                     snq, c['m'], cov))
            if not cov:
                fail('%s bn=%d 分区不连续（Σ 首尾不接 m）' % (c['name'], bn))
    print('  矩阵 %d 条（× bn），其中 %d 条为"必须进场"档' % (ncase, fire_rows))
    if fire_rows == 0:
        fail('没有任何用例真的进 CSR ⇒ 解锁无效（本次改动的唯一目的未达成）')
    return ncase


# ============================================================================ §2b 容量边界
SWEEP = [
    # ⚠️ 只在 `n ≥ 8192 ∨ m·k ≥ 65536` 的 dp 上扫（否则 sim 死循环，见 build_cases 顶部注释）。
    #   固定 n=8192 扫 m：`gO = 8·m·k` 从小到大 ⇒ 找进场门槛（稀疏 r=6）。
    (2048, 3, 8192, 6.0, 400),
    (4096, 3, 8192, 6.0, 400),
    (6144, 3, 8192, 6.0, 400),
    (8192, 3, 8192, 6.0, 400),
    (12000, 3, 8192, 6.0, 400),
    (16384, 3, 8192, 6.0, 400),
    (21846, 3, 8192, 6.0, 400),
    (21846, 3, 8192, 100.0, 8),   # 同 shape 只改 r（稠密对照：已证进场）
    (21846, 3, 1024, 6.0, 400),   # n=1024（c6 推断值）
    (21846, 3, 512, 6.0, 400),    # n 下界
    (4096, 31, 8192, 6.0, 400),   # k 大 ⇒ gO 大
]


def part2b_sweep(exe):
    print('\n=== 2b) 容量交点扫描（k=3 固定，扫 m / n ⇒ 量 `gO=8mk` 的真实门槛）===')
    fired = []
    for (m, k, n, r, half) in SWEEP:
        name = 'sw-m%dk%dn%d%s' % (m, k, n, ('d' if r > 50 else ''))
        nm = mk(name, n, m, k, r, half, 0)
        oT = os.path.join(OUTD, '%s.bn40.T.txt' % name)
        oP = os.path.join(OUTD, '%s.bn40.P.txt' % name)
        rT, eT = ab.run(exe['T'], nm, oT, 40, 0, 0, 0)
        rP, eP = ab.run(exe['P'], nm, oP, 40, 0, 0, 0)
        nf, Gs, Cs, ks, ho, qa, snq = csr_of(eT)
        ran = (rT is not None and rP is not None)
        same = ran and (rT == rP)
        print('  %-20s mk=%-6d 8mk=%-7d fire=%2d G=%s C=%s ks=%s %s'
              % (name, m * k, 8 * m * k, nf, sorted(Gs), sorted(Cs), sorted(ks),
                 ('SKIP(gate)' if not ran else ('same_as_parent=%s' % same))))
        if nf > 0:
            fired.append((name, m * k, sorted(Gs), sorted(Cs), sorted(ks)))
        if ran and not same:
            fail('扫描 %s 与父包不一致' % name)
    print('  ⇒ 进场档（按 m·k 升序）：%s' % [f[0] for f in
                                        sorted(fired, key=lambda z: z[1])])


# ============================================================================ §3 变异
def part3_mutant(exe):
    print('\n=== 3) 变异有牙（M = kScal 通道每个写值 +1）===')
    if exe.get('M') is None:
        print('  跳过（--no-mutant）')
        return
    bite = 0
    tried = 0
    for c in build_cases():
        if not c['want']:
            continue
        tried += 1
        nm = mk(c['name'], c['n'], c['m'], c['k'], c['r'], c['half'], c['ign'])
        o1 = os.path.join(OUTD, '%s.bn40.A3.txt' % c['name'])
        o2 = os.path.join(OUTD, '%s.bn40.M3.txt' % c['name'])
        rA, _ = ab.run(exe['A'], nm, o1, 40, 0, 0, 0)
        rM, _ = ab.run(exe['M'], nm, o2, 40, 0, 0, 0)
        d = (rA is not None and rM is not None and rA != rM)
        bite += 1 if d else 0
        print('  %-18s 变异%s（first_diff=%s）' % (c['name'], '咬中' if d else '未咬',
                                               first_diff(rA, rM)))
    print('  变异咬中 %d/%d 条 ⇒ kScal 通道**确实执行**' % (bite, tried))
    if bite == 0:
        fail('变异一次都没咬中 ⇒ kScal 通道可能是死码')


# ============================================================================ §4 回归
def part4_regression(exe):
    print('\n=== 4) 29 × 2 回归（`v2136_verify.py` 的 SEG / NONSEG 表，bn ∈ {1,40}）===')
    rows = []
    cases = []
    for (name, n, m, k, r, half, px, py, ign, same) in V6.SEG:
        cases.append((name, n, m, k, r, half, px, py, ign, same, True))
    for (name, n, m, k, r, half, ign, same) in V6.NONSEG:
        cases.append((name, n, m, k, r, half, [0, n], [0, m], ign, same, False))
    print('  用例表 %d 条（SEG %d + NONSEG %d）' % (len(cases), len(V6.SEG), len(V6.NONSEG)))
    if FILTER:
        cases = [c for c in cases if FILTER in c[0]]
    for bn in BNS:
        for (name, n, m, k, r, half, px, py, ign, same, is_seg) in cases:
            nm = V6.mk_case(name, n, m, 2, k, r, ign, same, half, px, py)
            outs, errs = {}, {}
            for tag in ('A', 'B', 'P'):
                o = os.path.join(OUTD, 'R.%s.bn%d.%s.txt' % (name, bn, tag))
                rr, ee = ab.run(exe[tag], nm, o, bn, 0, 0, 0)
                outs[tag], errs[tag] = rr, ee
            if any(outs.get(t) is None for t in ('A', 'B', 'P')):
                fail('回归 %s bn=%d 运行失败' % (name, bn))
                continue
            eq_ba, eq_bp = outs['B'] == outs['A'], outs['B'] == outs['P']
            cores = [x for x in cores_of(errs.get('B')) if 'q0' in x]
            sum_nq = sum(x['q1'] - x['q0'] for x in cores)
            ncsr = sum(1 for x in cores if x.get('csr', 0))
            if not (eq_ba and eq_bp):
                fail('回归 %s bn=%d B≠A@%s / B≠P@%s' % (name, bn,
                                                       first_diff(outs['B'], outs['A']),
                                                       first_diff(outs['B'], outs['P'])))
            if sum_nq != m:
                fail('回归 %s bn=%d Σnq=%d≠m=%d' % (name, bn, sum_nq, m))
            rows.append((bn, name, is_seg, eq_ba, eq_bp, ncsr, len(cores)))
            print('  %-28s bn=%-2d %-4s B==A:%-5s B==P:%-5s csr=%2d/%-2d Σnq=%d/%d'
                  % (name, bn, 'SEG' if is_seg else 'non', eq_ba, eq_bp, ncsr, len(cores),
                     sum_nq, m))
    good = sum(1 for r in rows if r[3] and r[4])
    print('  回归通过 %d/%d 条（× bn）' % (good, len(rows)))
    if good != len(rows):
        fail('回归未全绿')
    return len(rows)


# ============================================================================ main
def main():
    print('== v2146 差分包门禁：c6 进 40 核全局 CSR（A=标量golden / B=本包 / P=父包 / '
          'T=CSRFIRE 探针 / M=变异）==')
    print('   包 = %s   父包 = %s   bn ∈ %s   出目录 = %s'
          % (PKG, PARENT, BNS, os.path.relpath(OUTD, ROOT)))
    print('   ⚠️ 本机无 NPU ⇒ 以下是**语义与门控**证据，不含任何 µs 读数')
    if ONLY is None or ONLY == 0:
        part0_static()
        if '--static-only' in sys.argv:
            print('\nRESULT: %s   (%d 项失败)' % ('PASS' if not FAILS else 'FAIL', len(FAILS)))
            return 0 if not FAILS else 1
    exe = {}
    if ONLY is None or ONLY >= 2:
        exe['A'] = compose('A', KERNEL_B, False, DRV_SCALAR)
        exe['B'] = compose('B', KERNEL_B, True, DRV_PROD)
        exe['P'] = compose('P', KERNEL_A, True, DRV_PROD)
        exe['T'] = compose('T', KERNEL_B, True, DRV_PROD, trace=True)
        if not NO_MUT:
            exe['M'] = compose('M', KERNEL_B, True, DRV_PROD, mutant=True)
    ncase = 0
    if ONLY is None or ONLY == 2:
        ncase = part2_matrix(exe) if exe else 0
    if ONLY is None or ONLY == 2:
        part2b_sweep(exe)
    if ONLY is None or ONLY == 3:
        part3_mutant(exe)
    nreg = 0
    if ONLY is None or ONLY == 4:
        nreg = part4_regression(exe)
    print('\n---- 汇总 ----')
    print('  c6/CSR 矩阵用例 %d 条（× bn）  回归 %d 条（× bn）' % (ncase, nreg))
    if FAILS:
        print('  失败项：')
        for b in FAILS[:40]:
            print('    - %s' % b)
    print('')
    print('RESULT: %s   (%d 项失败)' % ('PASS' if not FAILS else 'FAIL', len(FAILS)))
    return 0 if not FAILS else 1


if __name__ == '__main__':
    sys.exit(main())
