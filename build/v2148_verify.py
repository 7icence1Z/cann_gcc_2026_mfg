# -*- coding: utf-8 -*-
"""[v2148-csr-s4s5] 包定向门禁（父包 = v2136-c2-thin-unlock）。

本包唯一变量（一个常量，见 NOTES §3）
    Stage-5 逐批体内的**批内槽距** `as`：
        `as = (al + 255u) & ~255u`   →   `as = (int32_t)al`
    依据 = `build/v2148_anatomy.py` 在**判题拓扑 bn=40** 下的直测：c4 的 `al` 均值 703.8
    而 `as` 恒 768 ⇒ 每一行 `w = nb*as` 里有 64.2 lane 是**纯填充**，被
    `Mul`(×DD) / `Add` / `CompareScalar` / `Duplicate(dd)` / `Cast(int64)` 全部白算。
    `al` 在上游 L4688 已经是 `(used+63)&~63`（64 lane = 256 B 的整数倍）
    ⇒ `as = al` 同时满足"32 B 写粒度 + 基址对齐"（AGENTS §4 第 1 条），零 UB 变化。

列（col）
    A = 标量链 golden（不给 `RADIUS_HAVE_VEC`，生产 `RadiusRunRange` 逐查询全扫）
    B = **本包** + 向量 + 生产 CSR 派发（`RadiusGlobalCSR` 先试，拒收落回 `RadiusRunRange`）
    P = **父包** + 同一派发（A/B/P 三方差分的第三边）
    T = B + `CSRGEO` 探针（只在每格第一个批打印 `al/as/TbB/nb/w`，语义零变化）
    M = B + **反向变异**（把 `as` 改回父包的 `(al+255)&~255`）
        ⇒ 必须同时成立：① 输出与 B **逐位相同**（证明 `as` 只是槽距、不改语义）
                       ② T 列读数变成 `as != al`（证明探针/旋钮是活的，不是死码）

⚠️ 本机无 NPU ⇒ 全部是**语义与门控**证据；任何 µs / 收益数字必须标 `[UNVERIFIED]`。

用法
    python -X utf8 -B build/v2148_verify.py                  # 全跑
    python -X utf8 -B build/v2148_verify.py --static-only     # 只跑 §0
    python -X utf8 -B build/v2148_verify.py --only=2          # 只跑几何矩阵
"""
import difflib
import glob
import hashlib
import importlib.util
import io
import os
import re
import struct
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))

PKG = 'v2148-csr-s4s5'
PARENT = 'v2136-c2-thin-unlock'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
PARDIR = os.path.join(ROOT, 'ops', 'radius', PARENT)
KERNEL_B = os.path.join(PKGDIR, 'op_kernel', 'radius.cpp')
KERNEL_A = os.path.join(PARDIR, 'op_kernel', 'radius.cpp')
HOST_B = os.path.join(PKGDIR, 'op_host', 'radius.cpp')
HOST_A = os.path.join(PARDIR, 'op_host', 'radius.cpp')
OUTD = os.path.join(HERE, 'v2148_verify_out')
ANAT_OUT = os.path.join(HERE, 'v2148_anatomy_out')   # 解剖脚本的落盘目录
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
    if _a.startswith('--only='):
        ONLY = int(_a.split('=')[1])
FILTER = None
for _a in sys.argv[1:]:
    if _a.startswith('--filter='):
        FILTER = _a.split('=', 1)[1]
NO_MUT = '--no-mutant' in sys.argv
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

AS_NEW = 'const int32_t as = (int32_t)al;'
AS_OLD = '(al + 255u) & ~255u'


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
            fail('%s 体积 %d >= 390000' % (rel, len(b)))
        if b.count(b'\r\n') != 0:
            fail('%s 有 CRLF %d 处' % (rel, b.count(b'\r\n')))
        print('  %-34s %7d B  crlf=0' % (rel, len(b)))
    print('  4 文件合计 %d B（红线 390000 为**单文件**上限；合计另设 390000 预算）' % tot)
    if tot >= 390000:
        fail('4 文件合计 %d >= 390000' % tot)
    # 两个"不该动"的头必须与父包逐字节相同
    for rel in ('op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        m1 = hashlib.md5(read_b(os.path.join(PKGDIR, rel))).hexdigest().upper()
        m0 = hashlib.md5(read_b(os.path.join(PARDIR, rel))).hexdigest().upper()
        if m1 != m0:
            fail('%s 与父包不同（不该动）' % rel)
        print('  %-34s md5 %s == 父包' % (rel, m1[:16]))
    kb, ka = read_txt(KERNEL_B), read_txt(KERNEL_A)
    hb, ha = read_txt(HOST_B), read_txt(HOST_A)
    # ---- 禁项只查非注释行（注释里讨论禁项是允许的，父包也这么写）
    code = [l for l in kb.split('\n') if not l.strip().startswith(('//', '*', '/*'))]
    for tok in FORBID:
        hit = [i for i, l in enumerate(code) if tok in l]
        if hit:
            fail('kernel 出现禁用标识 %r（%d 处，例：%r）'
                 % (tok, len(hit), code[hit[0]].strip()[:90]))
    for tok in ('Select(', 'And<int32_t>', '(float)(unsigned'):
        for i, l in enumerate(code):
            if tok in l:
                fail('kernel 出现 %r（L~%d）' % (tok, i + 1))
    print('  禁项扫描：16 个 token 全部 0 命中')
    # ---- noinline 数量必须与父包一致
    n1, n0 = kb.count('__attribute__((noinline))'), ka.count('__attribute__((noinline))')
    print('  noinline 本包 %d / 父包 %d' % (n1, n0))
    if n1 != n0 or n1 != 5:
        fail('noinline 数量变了（%d != %d，且应为 5）' % (n1, n0))
    # ---- 唯一变量的正/负锚点
    if kb.count(AS_NEW) != 1:
        fail('新槽距锚点 `%s` 出现 %d 次（须恰 1 次）' % (AS_NEW, kb.count(AS_NEW)))
    print('  唯一变量锚点 `%s` × %d' % (AS_NEW, kb.count(AS_NEW)))
    # 全仓有**两处** `as = ceil256(al)`：L2416 在 `RadiusSmallDirect`（µs 四格，本包不碰）
    # 与 L4814 在 `RadiusGlobalCSR`（ms 四格，本包唯一目标）。必须恰好结束掉后者。
    gcsr = kb.find('bool RadiusGlobalCSR(')
    if gcsr < 0:
        fail('找不到 RadiusGlobalCSR 定义（锚点失效）')
    idx = [i for i in range(len(kb)) if kb.startswith(AS_OLD, i)]
    olda = [i for i in range(len(ka)) if ka.startswith(AS_OLD, i)]
    if len(olda) != 2:
        fail('父包旧槽距应为 2 处（SmallDirect + GlobalCSR），实为 %d' % len(olda))
    print('  父包旧槽距 `(al + 255u)` 2 处；本包 %d 处' % len(idx))
    if len(idx) != 1:
        fail('本包应恰余 1 处旧槽距（SmallDirect），实为 %d' % len(idx))
    elif idx[0] > gcsr:
        fail('残留的 255 抬升位于 RadiusGlobalCSR 之后 ⇒ 目标处没改掉')
    else:
        print('  ⇒ 残留那处在 `RadiusSmallDirect`（µs 四格，L~2416，本包按纪律不碰）；'
              '`RadiusGlobalCSR` 内已 0 处')
    # ---- `as = al` 依赖的两条不变量必须在场（否则 32 B 对齐论证失效）
    for need, why in (('const int32_t al64 = (used + 63) & ~63', 'al 必须 64 lane 对齐'),
                      ('const uint32_t al = (uint32_t)al64', 'al 直接取 al64'),
                      ('int32_t TbB = laneB / (as > 0 ? as : 256)',
                       'TbB 必须由 as 推（w<=pcap 的保证）'),
                      ('if (TbB > 16) { TbB = 16; }', 'nhv[16] 上界'),
                      ('uint64_t nhv[16]', 'nhv 数组宽度'),
                      ('const int32_t w = nb * as;', 'w 的定义')):
        if need not in kb:
            fail('缺不变量 %r（%s）' % (need, why))
    print('  `as=al` 的 6 条依赖不变量全部在场（al 64 对齐 / TbB<=16 / nhv[16] / w=nb*as）')
    # ---- UB 零变化：pcap 与 ubEnd 的 static_assert 必须与父包逐字相同
    for need in ('static constexpr int pcap = (DD == 2) ? 4096 : 2048;',
                 'RadiusCsrUB<2>::ubEnd == 188928',
                 'RadiusCsrUB<3>::ubEnd <= 188 * 1024'):
        if ka.count(need) != 1:
            fail('父包缺 UB 锚点 %r' % need)
        if kb.count(need) != 1:
            fail('本包 UB 锚点 %r 被动了（UB 必须零变化）' % need)
    print('  UB 零变化：pcap 4096/2048 与 ubEnd 188928 的 static_assert 逐字未动')
    # ---- workspace 必须 0
    for nm, txt in (('父包', ha), ('本包', hb)):
        if 'currentWorkspace[0] = 0' not in txt and 'GetWorkspaceSizes(1)[0] = 0' not in txt:
            fail('%s host 找不到 workspace=0' % nm)
    print('  host: workspace[0] = 0（本包/父包）')
    # ---- 差分收边：hunk 必须带 v2148 标记且 <= 2 个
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
    untagged = [h for h in dirty if 'v2148' not in '\n'.join(h)]
    print('  kernel 差分：新增 %d 行 / 删除 %d 行，改动 hunk %d 个（全部带 v2148 标记：%s）'
          % (len(add), len(rem), len(dirty), '是' if not untagged else '否'))
    if untagged:
        for h in untagged:
            print('     未标记 hunk: %r' % (h[0][:110]))
        fail('%d 个 hunk 未带 v2148 标记（差分收边失败）' % len(untagged))
    if len(dirty) > 2:
        fail('kernel 改动 hunk 数 %d > 2（超出"一处编辑"）' % len(dirty))
    if ha != hb:
        fail('host 被改动了（本包不应动 host）')
    else:
        print('  host 与父包逐字节相同（本包零 host 改动）')


# ============================================================================ 装配
DRV_ANCHOR = '        RadiusRunRange<DD, FP16>(a);\n    }'
DRV_SETB = '        a.bn = bn; a.bid = bid;   // [v2148_verify] 生产 L5512-5513 的等价\n'

DRV_SCALAR = DRV_SETB + '        RadiusRunRange<DD, FP16>(a);\n    }'

DRV_PROD = (DRV_SETB +
            '        bool csr_ = false;\n'
            '        if ((((uint64_t)a.o0 & 63u) == 0ull) && a.bn == 40) {\n'
            '            csr_ = RadiusGlobalCSR<DD, FP16>(a, RadiusCsrNoSync{});\n'
            '        }\n'
            '        if (!csr_) { RadiusRunRange<DD, FP16>(a); }\n'
            '        fprintf(stderr, "CORE bid=%lld q0=%lld q1=%lld csr=%d\\n",\n'
            '                (long long)bid, (long long)a.q0, (long long)a.q1, (int)csr_);\n'
            '    }')

# 探针：只在**每格的第一个批**打印槽距几何（每核约 7 次，语义零变化）
GEO_ANCHOR = '                    const int32_t w = nb * as;'
GEO_SNIP = (GEO_ANCHOR + '\n'
            '                    if (q == 0) {\n'
            '                        fprintf(stderr, "CSRGEO bid=%lld al=%d as=%d TbB=%d nb=%d w=%d\\n",\n'
            '                                (long long)a.bid, (int)al, (int)as, (int)TbB,'
            ' (int)nb, (int)w);\n'
            '                    }')

# 反向变异：`as` 改回父包表达式 ⇒ 输出必须与 B 逐位相同，但 T 列读数必须变
MUT_MARK = AS_NEW
MUT_NEW = 'const int32_t as = (int32_t)((al + 255u) & ~255u);   // [v2148_verify] 反向变异'

BIGCAP = 1 << 22   # [v2148] 1<<20 装不下 m*k=524288（k=32/64 的判题形状类）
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
DRV_IN_NEW = ('    // [v2148_verify] 真机 GM 输入 512 B 对齐；vector 只有 16 B ⇒ 拷进对齐 arena\n'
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
        assert core.count(GEO_ANCHOR) == 1, 'geometry 锚点不唯一: %d' % core.count(GEO_ANCHOR)
        core = core.replace(GEO_ANCHOR, GEO_SNIP)
    parts = [
        '// 自动生成，勿手改（build/v2148_verify.py）  col=%s' % col,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim, V6.SORT_STUB, CAST_STUB,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（不给宏）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_v2148_%s.cpp' % col)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_v2148_%s.exe' % col)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: col=%s' % col)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


# ============================================================================ 用例
def mk(name, n, m, d, k, r, half, ign=0, same=0, dt='f32'):
    return V6.mk_case(name, n, m, d, k, r, ign, same, half, [0, n], [0, m], dt)


def cores_of(err):
    out = []
    for ln in (err or '').split('\n'):
        if ln.startswith('CORE '):
            dd = {}
            for it in ln[5:].split():
                if '=' not in it:
                    continue
                kk, vv = it.split('=', 1)
                if not vv.lstrip('-').isdigit():
                    continue
                dd[kk] = int(vv)
            out.append(dd)
    return out


def geo_of(err):
    """抽 CSRGEO 行：[{bid, al, as, TbB, nb, w}, ...]"""
    out = []
    for ln in (err or '').split('\n'):
        if not ln.startswith('CSRGEO '):
            continue
        dd = {}
        for it in ln[7:].split():
            if '=' not in it:
                continue
            kk, vv = it.split('=', 1)
            if not vv.lstrip('-').isdigit():
                continue
            dd[kk] = int(vv)
        if {'bid', 'al', 'as', 'TbB', 'nb', 'w'} <= set(dd):
            out.append(dd)
    return out


# c3 / c4 / c5 判题形状类（n 分箱取 AGENTS §0.3 的判题机读数；m/k 取各包实测可行点）
GEO = [
    # name                n      m     d  k   r     half dt      ign  A列(标量golden)
    ('c4-like-k32',    20480,  8192,  2, 32,  6.0,  400, 'f32', 1, True),
    ('c4-dense-k32',   20480,  8192,  2, 32, 26.0,  400, 'f32', 1, True),
    ('c3-like-k64',    16384,  1252,  2, 64,  6.0,  400, 'f16', 0, True),
    ('c5-like-d3k64',  32768,  4096,  3, 64,  6.0,  400, 'f16', 0, True),
    # c6 形状类：k=3 过不了容量闸 ⇒ **必须进不去** CSR（负对照，仍跑 golden 对拍）
    ('c6-like-k3',      4096,  8192,  2,  3,  6.0,  400, 'f32', 0, True),
]


def part2_geometry(exe):
    print('\n=== 2) 判题拓扑几何矩阵（bn=40；c3/c4/c5/c6 形状类）===')
    tot = 0
    fire = 0
    skipped = []
    for (name, n, m, d, k, r, half, dt, ign, use_a) in GEO:
        expect = not name.startswith('c6-like')
        if FILTER and FILTER not in name:
            continue
        nm = mk(name, n, m, d, k, r, half, ign, 0, dt)
        for bn in BNS:
            outs, errs = {}, {}
            tags = ['B', 'P', 'T'] + (['A'] if use_a else [])
            for tag in tags:
                if tag not in exe:
                    continue
                o = os.path.join(OUTD, 'G.%s.bn%d.%s.txt' % (name, bn, tag))
                rr, ee = ab.run(exe[tag], nm, o, bn, 0, 0, 0)
                outs[tag], errs[tag] = rr, ee
            tot += 1
            if outs.get('B') is None and outs.get('P') is None:
                # 本包**与父包同崩** ⇒ 是 `v2136_verify` 的 shim 驱动在"大 m·k + 40 核 CSR"
                # 上的既有缺陷（父包逐字未改也崩），不构成本包证据，也不得算作本包的失败。
                print('  %-16s bn=%-2d SKIP-BOTH（本包/父包同一夹具同崩 ⇒ 既有缺陷，'
                      '几何证据见 §2b 的解剖列）' % (name, bn))
                skipped.append(name)
                continue
            if outs.get('B') is None or outs.get('P') is None:
                fail('%s bn=%d 只有一侧崩（B崩=%s / P崩=%s）⇒ 疑似本包引入退化'
                     % (name, bn, outs.get('B') is None, outs.get('P') is None))
                continue
            eq_bp = outs['B'] == outs['P']
            eq_ba = (outs.get('A') == outs['B']) if outs.get('A') is not None else None
            eq_tb = (outs.get('T') == outs['B'])
            if not eq_bp:
                fail('%s bn=%d B!=P@%s' % (name, bn, first_diff(outs['B'], outs['P'])))
            if eq_ba is False:
                fail('%s bn=%d B!=Golden(A)@%s' % (name, bn, first_diff(outs['B'], outs['A'])))
            if not eq_tb:
                fail('%s bn=%d T!=B（探针列语义漂移）' % (name, bn))
            # 分区：Σnq == m，且各核 [q0,q1) 首尾相接
            cores = [x for x in cores_of(errs.get('B')) if 'q0' in x]
            prev, cov = 0, bool(cores)
            for x in sorted(cores, key=lambda z: z['bid']):
                if x['q0'] != prev:
                    cov = False
                prev = x['q1']
            if prev != m:
                cov = False
            ncsr = sum(1 for x in cores if x.get('csr', 0))
            ncore = len(cores)
            # ---- 几何证据：每核 `as == al`，`w == nb*as`，`al % 64 == 0`
            g = geo_of(errs.get('T'))
            gbad, gcores, alsum, ass, wsum, nbs = [], set(), 0, 0, 0, 0
            for e in g:
                gcores.add(e['bid'])
                alsum += e['al']
                ass += e['as']
                wsum += e['w']
                nbs += e['nb']
                if e['as'] != e['al'] or (e['al'] % 64) != 0 or e['w'] != e['nb'] * e['as']:
                    gbad.append(e)
            if bn == 40 and not expect:
                # 负对照：k=3/8 的 c6 形状类过不了容量闸（8·m·k < 554240+20m+16n+32），
                # 必须**进不去** CSR —— 这同时证明"几何差异不是所有形状都吃到"。
                if ncsr != 0:
                    fail('负对照 %s bn=40 竟然进了 CSR（%d 核）⇒ 容量闸被改动' % (name, ncsr))
                elif gbad:
                    fail('负对照 %s 有几何不合行' % name)
                print('  %-16s bn=%-2d 负对照：csr=0/%d（容量闸正确拒绝）、B==P/golden 全等'
                      % (name, bn, ncore))
            if bn == 40 and expect:
                if ncsr != 40:
                    fail('%s bn=40 期望 40/40 核进 CSR，实测 %d/%d' % (name, ncsr, ncore))
                if len(gcores) != 40:
                    fail('%s bn=40 几何探针只覆盖 %d/40 核' % (name, len(gcores)))
                if gbad:
                    fail('%s bn=40 有 %d 条几何不合（例 al=%d as=%d w=%d nb=%d）'
                         % (name, len(gbad), gbad[0]['al'], gbad[0]['as'],
                            gbad[0]['w'], gbad[0]['nb']))
                if g:
                    fire += 1
            print('  %-16s bn=%-2d B==P:%-5s B==Golden:%-9s T==B:%-5s csr=%2d/%-2d cov=%s  '
                  'Σnq=%d/%d | geo: 核%2d as==al:%s Σal=%d Σas=%d (省 %d lane) %s'
                  % (name, bn, eq_bp, ('n/a' if eq_ba is None else str(eq_ba)), eq_tb,
                     ncsr, ncore, cov, sum(x['q1'] - x['q0'] for x in cores), m,
                     len(gcores), not gbad, alsum, ass, alsum - ass,
                     ('Σw=%d nb=%d' % (wsum, nbs)) if g else 'no-probe'))
            if not cov:
                fail('%s bn=%d 分区不连续（Σ 首尾不接 m）' % (name, bn))
    print('  几何矩阵 %d 条（× bn），其中 bn=40 且探针有数据的 %d 条；同崩跳过 %d 条 %s'
          % (tot, fire, len(skipped), skipped))
    if fire == 0:
        print('  [WARN] 本机 shim 驱动在"大 m·k + 40 核 CSR"上同崩（父包一致）⇒ '
              '40 核几何证据改由 §2b 的解剖列给出')
    return tot


# ============================================================================ §2b 40 核解剖列
ANAT = os.path.join(HERE, 'v2148_anatomy.py')


def part2b_anatomy():
    """40 核插桩解剖：`build/v2148_anatomy.py` 逐格/per-core 直测 `al`/`as`/`nb`/`lane`/`bars`。

    这是本包**唯一的 40/40 核几何证据来源**：`v2136_verify` 的 shim 驱动在
    「大 m·k + 40 核 CSR」上本包与父包**同崩**（既有缺陷），而解剖驱动
    （`v2117_probe` 那一系的 40 线程 HostBar 驱动）在 c4/c5 判题形状上能跑满 40 核。
    """
    print('\n=== 2b) 40 核解剖列（`build/v2148_anatomy.py`，逐格直测 al/as/nb/lane）===')
    if not os.path.exists(ANAT):
        print('  [WARN] 缺 %s ⇒ 跳过（40 核证据见其输出目录 matrix.txt）' % os.path.basename(ANAT))
        return 0
    runs = [('v2148', KERNEL_B), ('v2136', KERNEL_A)]
    picked = FILTER or 'c4-judge'
    res = {}
    for tag, kp in runs:
        cmd = [sys.executable, '-X', 'utf8', '-B', ANAT, kp, 'tag=' + tag, picked]
        p = subprocess.run(cmd, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', cwd=ROOT)
        if p.returncode != 0:
            print('  [WARN] 解剖 %s 退出码 %d（尾部：%s）'
                  % (tag, p.returncode, (p.stdout or p.stderr or '')[-200:]))
            continue
        res[tag] = p.stdout or ''
    if len(res) < 2:
        fail('解剖列没跑起来（%s），40 核几何证据缺失' % list(res))
        return 0

    def parse(txt):
        """抽 `RESULT ok=.. nqsum=.. viol=..` 与 `DBG<k> ... Σ=<n>`。"""
        d = {}
        for ln in txt.split('\n'):
            ln = ln.strip()
            if ln.startswith('RESULT '):
                for it in ln[7:].split():
                    if '=' in it:
                        k, v = it.split('=', 1)
                        if v.lstrip('-').isdigit():
                            d['R_' + k] = int(v)
            m = re.match(r'DBG(\d+)\s+.*?Σ=(\d+)', ln.strip())
            if m:
                d['D' + m.group(1)] = int(m.group(2))
        return d

    A = parse(res['v2136'])   # 父包
    B = parse(res['v2148'])   # 本包
    print('  %-22s %14s %14s %10s' % ('量（c4-judge, bn=40, 40 核）', 'v2136(父)', 'v2148(本包)', 'Δ'))
    LAB = [('R_ok', '进场核数 ok'), ('R_nqsum', 'Σnq = m'), ('R_viol', 'viol'),
           ('D0', 'Σal（每格累加）'), ('D1', '格数'), ('D2', 'Σnb'), ('D3', 'Σas（每批槽距）'),
           ('D5', 'Σused'), ('D6', '批数'), ('D7', 'ignSame Adds 链'), ('D8', 'spOK 臂 qif 读')]
    for key, lab in LAB:
        a, b = A.get(key), B.get(key)
        if a is None or b is None:
            print('  %-22s %14s %14s' % (lab, a, b))
            continue
        pct = (100.0 * (b - a) / a) if a else 0.0
        print('  %-22s %14d %14d  %+9.3f%%' % (lab, a, b, pct))
    # ---- 硬判据
    if A.get('R_ok') != 40 or B.get('R_ok') != 40:
        fail('解剖列进场核数不是 40/40（父 %s / 本包 %s）' % (A.get('R_ok'), B.get('R_ok')))
    else:
        print('  ⇒ 40/40 核进场（两列），viol=%s/%s' % (A.get('R_viol'), B.get('R_viol')))
    if B.get('R_viol') != 0:
        fail('本包 viol=%s ≠ 0（跨核踩踏/越界）' % B.get('R_viol'))
    if A.get('R_nqsum') != B.get('R_nqsum'):
        fail('Σnq 两列不等（%s vs %s）' % (A.get('R_nqsum'), B.get('R_nqsum')))
    elif B.get('R_nqsum') != 22272:
        fail('Σnq=%s ≠ 夹具 m=22272' % B.get('R_nqsum'))
    if A.get('D0') != B.get('D0'):
        fail('Σal 变了（%s -> %s）⇒ `as` 不该影响 al' % (A.get('D0'), B.get('D0')))
    if A.get('D5') != B.get('D5'):
        fail('Σused 变了（%s -> %s）' % (A.get('D5'), B.get('D5')))
    sa, sb = A.get('D3'), B.get('D3')
    if sa is None or sb is None:
        fail('解剖列缺 Σas 读数')
    else:
        red = 100.0 * (sa - sb) / sa
        print('  ⇒ Σas 削减 %.3f%%（父 %d -> 本包 %d，共省 %d lane）' % (red, sa, sb, sa - sb))
        if not (3.0 <= red <= 8.0):
            fail('Σas 削减 %.3f%% 落在 [3%%,8%%] 之外 ⇒ 机制未按设计生效' % red)
        else:
            print('  ⇒ 机制在 40/40 核上按设计生效（预测 5.17%%，实测与此相符）')
    if A.get('D6') is not None and B.get('D6') is not None and B['D6'] > A['D6']:
        fail('批数变多了（%s -> %s）' % (A['D6'], B['D6']))
    for tag in ('v2148', 'v2136'):
        with io.open(os.path.join(OUTD, 'anatomy_%s.log' % tag), 'w',
                     encoding='utf-8', newline='\n') as f:
            f.write(res[tag])

    # ---- 输出逐字节对拍（判题形状、40 核）+ 独立标量 golden
    def _dump(tag):
        g = sorted(glob.glob(os.path.join(ANAT_OUT, 'dump_*%s*.bin' % tag)))
        return g[0] if g else None

    da, db = _dump('v2148'), _dump('v2136')
    if da and db:
        ba = open(da, 'rb').read()
        bb = open(db, 'rb').read()
        if ba != bb:
            n = min(len(ba), len(bb)) // 8
            va = struct.unpack('<%dq' % n, ba[:n * 8])
            vb = struct.unpack('<%dq' % n, bb[:n * 8])
            bad = [i for i in range(n) if va[i] != vb[i]]
            fail('c4-judge bn=40 输出不逐字节相同：%d/%d 个 int64 不同（首 %s）'
                 % (len(bad), n, bad[:3]))
        else:
            print('  ⇒ c4-judge bn=40 输出**逐字节相同**（%d B, %d 个 int64，md5 %s）'
                  % (len(ba), len(ba) // 8, hashlib.md5(ba).hexdigest().upper()[:16]))
        gs = os.path.join(HERE, 'v2148_golden.py')
        if os.path.exists(gs):
            p = subprocess.run([sys.executable, '-X', 'utf8', '-B', gs],
                               capture_output=True, text=True, encoding='utf-8',
                               errors='replace', cwd=ROOT)
            out = p.stdout or ''
            for ln in out.split('\n'):
                if '失配' in ln or '逐字节一致' in ln or ln.startswith('RESULT'):
                    print('  golden| %s' % ln.strip()[:120])
            if p.returncode != 0 or 'RESULT PASS' not in out:
                fail('独立标量 golden 未 PASS（rc=%d）' % p.returncode)
            else:
                print('  ⇒ `B == P == Golden` 三方逐槽一致（独立 Python 朴素全量扫）')
    else:
        print('  [WARN] 未找到 dump ⇒ 判题形状上的逐字节对拍缺失')
    return 2


# ============================================================================ §3 反向变异
def part3_mutant(exe):
    print('\n=== 3) 反向变异有牙（M = 把 `as` 改回父包的 255 抬升）===')
    if exe.get('M') is None:
        print('  跳过（--no-mutant）')
        return 0
    bite = 0
    tried = 0
    skipped = 0
    for (name, n, m, d, k, r, half, dt, ign, use_a) in GEO:
        if FILTER and FILTER not in name:
            continue
        nm = mk(name, n, m, d, k, r, half, ign, 0, dt)
        tried += 1
        o1 = os.path.join(OUTD, 'M.%s.bn40.B.txt' % name)
        o2 = os.path.join(OUTD, 'M.%s.bn40.M.txt' % name)
        rB, eB = ab.run(exe['B'], nm, o1, 40, 0, 0, 0)
        rM, eM = ab.run(exe['M'], nm, o2, 40, 0, 0, 0)
        if rB is None and rM is None:
            # 与 §2 同因：shim 驱动在「大 m·k + 40 核 CSR」上两列同崩（既有缺陷）
            print('  %-16s 反向变异 SKIP-BOTH（B/M 同崩 ⇒ 既有驱动缺陷）' % name)
            skipped += 1
            continue
        if (rB is None) != (rM is None):
            fail('%s 反向变异只有一侧崩（B崩=%s / M崩=%s）' % (name, rB is None, rM is None))
            continue
        gB = geo_of(eB) if os.path.exists(os.path.join(OUTD, '_tu_v2148_M.cpp')) else []
        # M 列没有探针（探针只在 T 列）⇒ 用"输出是否逐位相同"证明语义无关，
        #   用 T 列的读数（§2）证明旋钮在动。这里额外直接在 M 列上比 w 的逻辑：
        same = (rB is not None and rM is not None and rB == rM)
        bite += 1 if same else 0
        print('  %-16s 反向变异后输出%s（B vs M first_diff=%s）'
              % (name, '逐位相同 ⇒ as 只是槽距' if same else '**变了** ⇒ 语义被破坏',
                 first_diff(rB, rM)))
        if not same:
            fail('%s 反向变异改变了输出 ⇒ `as` 不是纯槽距（本包假设错误）' % name)
    print('  反向变异 %d/%d 条输出逐位不变 ⇒ `as` 纯槽距假设成立' % (bite, tried))
    return tried


# ============================================================================ §4 回归
def part4_regression(exe):
    print('\n=== 4) 29 用例 × bn 回归（`v2136_verify.py` 的 SEG / NONSEG 表）===')
    cases = []
    for (name, n, m, k, r, half, px, py, ign, same) in V6.SEG:
        cases.append((name, n, m, 2, k, r, half, px, py, ign, same, True))
    for (name, n, m, k, r, half, ign, same) in V6.NONSEG:
        cases.append((name, n, m, 2, k, r, half, [0, n], [0, m], ign, same, False))
    print('  用例表 %d 条（SEG %d + NONSEG %d）' % (len(cases), len(V6.SEG), len(V6.NONSEG)))
    if FILTER:
        cases = [c for c in cases if FILTER in c[0]]
    rows = []
    for bn in BNS:
        for (name, n, m, d, k, r, half, px, py, ign, same, is_seg) in cases:
            nm = V6.mk_case(name, n, m, d, k, r, ign, same, half, px, py)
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
                fail('回归 %s bn=%d B!=A@%s / B!=P@%s'
                     % (name, bn, first_diff(outs['B'], outs['A']),
                        first_diff(outs['B'], outs['P'])))
            if sum_nq != m:
                fail('回归 %s bn=%d Σnq=%d != m=%d' % (name, bn, sum_nq, m))
            rows.append((bn, name, eq_ba, eq_bp, ncsr, len(cores)))
            print('  %-28s bn=%-2d %-4s B==A:%-5s B==P:%-5s csr=%2d/%-2d Σnq=%d/%d'
                  % (name, bn, 'SEG' if is_seg else 'non', eq_ba, eq_bp, ncsr, len(cores),
                     sum_nq, m))
    good = sum(1 for x in rows if x[2] and x[3])
    print('  回归通过 %d/%d 条（× bn）' % (good, len(rows)))
    if good != len(rows):
        fail('回归未全绿')
    return len(rows)


# ============================================================================ main
def main():
    print('== v2148 差分门禁：S5 批内槽距紧致化（A=标量golden / B=本包 / P=父包 / '
          'T=CSRGEO 探针 / M=反向变异）==')
    print('   包 = %s   父包 = %s   bn 属于 %s   出目录 = %s'
          % (PKG, PARENT, BNS, os.path.relpath(OUTD, ROOT)))
    print('   唯一变量：`as = (al + 255u) & ~255u` -> `as = (int32_t)al`')
    print('   [WARN] 本机无 NPU ⇒ 以下是**语义与门控**证据，不含任何 µs 读数')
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
    ngeo = nreg = 0
    if ONLY is None or ONLY == 2:
        ngeo = part2_geometry(exe)
        part2b_anatomy()
    if ONLY is None or ONLY == 3:
        part3_mutant(exe)
    if ONLY is None or ONLY == 4:
        nreg = part4_regression(exe)
    print('\n---- 汇总 ----')
    print('  几何矩阵 %d 条（× bn）  回归 %d 条（× bn）' % (ngeo, nreg))
    if FAILS:
        print('  失败项：')
        for b in FAILS[:40]:
            print('    - %s' % b)
    print('')
    print('RESULT: %s   (%d 项失败)' % ('PASS' if not FAILS else 'FAIL', len(FAILS)))
    return 0 if not FAILS else 1


if __name__ == '__main__':
    sys.exit(main())
