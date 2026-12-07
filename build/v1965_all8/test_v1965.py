# -*- coding: utf-8 -*-
"""[v1965-all8-breakthrough] 八格破冰包的**本包专属**门禁：三列对拍 + 机制插桩。

## 为什么六道常设门禁对本包都"零覆盖"

| 门禁 | 用什么实例调内核 | 对本包的信息量 |
|---|---|---|
| `_suite_vec` / `_suite_cells` / `_suite_seg` / `v1032_pc` | `RadiusRunRange<DD,FP16>(a)`（`SMALL_US` 取默认 **false**） | 只覆盖 c6 / c3 / segvec 三条新臂；**`RadiusSmallDirect` 直通（c1/c7/c8）一次不编译** |
| `_prefire_check` | 只数结构 / 目录 / md5 | **零**运行期信息 |
| `_suite_vec`/`_suite_cells`/`_suite_seg` | `bn = 1` | c6 的"每核 1 个查询块"、c3 的 `nc = 40` 分区、`m/40` 的 `qb` 相位**全不触发** |
| 全部 | `build/research/2dtile/drv.cpp` 把 `o0` 钉在 `vector+64`（只保证 16 B） | 本包新臂里的**真机 32 B / 64 B 对齐闸**开或关不可控 |
| 全部 | 恒满窗 `[0,E)` | c6/cells 的**逐查询写回裁剪**（`a0/b0/a1/b1`）零覆盖 |

⇒ 本脚本用 `build/v1965_all8/drv_v1965.cpp`（本包专属驱动，见该文件头注释）把
`SMALL_US` 实例、`bn`、`o0` 的 64 B 相位、`x`/`y` 的 32 B 相位、`Process()` 窗口切分
**全部显式化**，并只编 **2 列**（不是 5 列，省一半编译时间）：

    REF = 不定义 `RADIUS_HAVE_VEC`  ⇒ 逐查询标量链（语义 oracle，`small` 两种取值同一条链）
    VEC = 定义 `RADIUS_HAVE_VEC`    ⇒ 同一份内核；`small=0/1` 编译期两套实例**同一二进制**

## 预登记判据（跑之前写死，跑完只准照抄结论）

  P1 **逐字节**：每个 (用例, bn, ofs, mode, small, xmis, ymis) 上 `REF == VEC`。任何一处不等即 FAIL。
  P2 **机制真跑**（AGENTS §9 ⑳"`bn=40` 通过 ≠ 机制被验证"）：按用例声明的最小命中数检查插桩计数：
       c6 臂 `hit > 0`、cells 臂 `cells > 0`、`RadiusSmallDirect` `us4 > 0`、segvec `seg > 0`、
       c6 的 `y` 标量兜底 `yfb > 0`。**闸该关的用例必须 `== 0`**（`k%8==0` 的 c6、`x` 错位的 c6）。
  P3 **对齐闸 fail-closed**：`xmis=16` 的 c6 用例 `hit == 0` 且输出仍与 REF 逐字节同
       ⇒ 闸只降速不改变语义（真机 `ACL 507015` 的防线就是这么用的）。
  P4 **`y` 错位必须有等价兜底**：`ymis=8` 时 `yfb > 0` 且 `hit > 0` 且逐字节同
       ⇒ `DataCopy` 的 GM 基址规则被标量装载替换掉，不是"跳过该查询"。
  P5 **每核负载自证**：`Σnq == m`（`q0 = m*bid/bn` 逐核累加），并打印 `bn=40` 下
       **每个核的 `nq`** 与"有工作核数"；c6 用例还要打印 `qb` 相位分布（`qb % 4`）——
       本包 c6 的 `y` DMA 支正是靠 `qb % 4 == 0` 判的。
  P6 **运行期 0 崩溃 / 0 金丝雀**：驱动在 `o0` 两侧各放 64 槽 `424242`，任何越界写即 FAIL。
  P7 **源码静态自检**（防回退）：4 个上传文件总字节 `< 390 KB`、`\r\n == 0`、
       `op_host/radius.cpp` 与父包 `v1942-cells-novs` **字节相同**（md5）、
       `workspace` 仍为 0（`GetWorkspaceSizes` 只写 `[0] = 0`）、
       四条新臂的关键符号都还在。

## 已知边界（不许当证据用）

* 这是**语义**对拍 + 运行期计数，**不是时间读数**；任何性能结论一律 `[UNVERIFIED]`。
* 桩（`build/research/2dtile/shim2dt.h`）**不实现**"`DataCopy` 的 GM 源地址必须 32 B 对齐"、
  "向量写按 32 B 落盘"这两条硬件规则 ⇒ 本脚本**不能**证明"对齐闸真的挡住了 507015"，
  只能证明"闸关掉时语义不变"。真机规则仍只有官方文档 + 项目内四份判题读数作依据。
* 桩不实现"AICore 禁 `unsigned ↔ 浮点` 强转"这条编译器语义 ⇒ 本脚本对此零校验
  （静态自检 P7 里只做正则体检，最终仍以平台编译日志为准）。

用法：
    python -X utf8 -B build/v1965_all8/test_v1965.py [包名=v1965-all8-breakthrough]
"""
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
DRV = os.path.join(HERE, 'drv_v1965.cpp')
assert os.path.isfile(AB), AB
assert os.path.isfile(DRV), DRV

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1965-all8-breakthrough'
PKGDIR = os.path.join(ROOT, 'ops', 'radius', PKG)
KERNEL = os.path.join(PKGDIR, 'op_kernel', 'radius.cpp')
HOSTF = os.path.join(PKGDIR, 'op_host', 'radius.cpp')
PARENT = 'v1942-cells-novs'
PHOST = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_host', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
CASEF = os.path.join(OUTD, '_case_%d.txt' % os.getpid())
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


# =====================================================================
# 0. 用例矩阵（全部按判题形状的**已知分箱**造：c4 n∈[16384,24576)、c5 n∈[57344,65536)、c6 n<8192）
#
#   字段: name, n, m, d, k, r, dtype, ign, bx, by, bn, ofs, mode, small, xmis, ymis, need
#   `need` = 预登记的**最小**插桩计数（None = 不检查）；键见 P2。
# =====================================================================
CASES = [
    # ---- c6：单批、fp32、n<8192、k%8!=0、m 大 ⇒ 每核 nq≈307、qc0 多为非 4 的倍数（y 必须走标量兜底）
    #   ⚠️ `r` 必须小：c6 的门里有 `cnt <= kPack(1024)`，r=6.0 时域内 6000 点全进本格盒
    #     ⇒ `cnt=6000 > 1024` ⇒ 整臂 fail-closed（第一次跑就是这么拿到 `c6hit=0` 的、且**逐字节仍相同**，
    #     那正是"超容就交回旧路"这条设计的证据，但那样测不到新臂）。r=0.5 ⇒ 每格盒 ≈73 候选。
    ('c6-d2f32-n6000-k10',      6000, 12288, 2, 10, 0.25, 'f32', 0, 1, 1, 40, 0, 0, 0, 0, 0,
     {'c6hit': 1, 'yfb': 1}),
    # 同一形状换满窗（mode=1）⇒ 分离"窗口切分"与"写回裁剪"
    ('c6-d2f32-n6000-k10-win',  6000, 12288, 2, 10, 0.25, 'f32', 0, 1, 1, 40, 0, 1, 0, 0, 0,
     {'c6hit': 1}),
    # k%8==0 ⇒ c6 的门必须**判负**（`(kk & 7) == 0` 那一行）；这条同时是 P2 的负向对照
    ('c6-d2f32-n6000-k32-decl', 6000, 12288, 2, 32, 0.25, 'f32', 0, 1, 1, 40, 0, 0, 0, 0, 0,
     {'c6hit': 0}),
    # x 32 B 错位 ⇒ 对齐闸 fail-closed（P3）
    ('c6-d2f32-xmis16',         6000, 12288, 2, 10, 0.25, 'f32', 0, 1, 1, 40, 0, 0, 0, 16, 0,
     {'c6hit': 0}),
    # y 32 B 错位 ⇒ 标量兜底必须等价（P4）
    ('c6-d2f32-ymis8',          6000, 12288, 2, 10, 0.25, 'f32', 0, 1, 1, 40, 0, 0, 0, 0, 8,
     {'c6hit': 1, 'yfb': 1}),
    # 超容 fail-closed 的**正向证据**：r=6.0 ⇒ cnt=6000 > 1024 ⇒ `hit==0` 且逐字节仍同
    ('c6-d2f32-overcap-r6',     6000, 12288, 2, 10, 6.0, 'f32', 0, 1, 1, 40, 0, 0, 0, 0, 0,
     {'c6hit': 0, 'yfb': 1}),
    # ---- c4 形状：单批、fp32、n 大、k=32、ignSame=1 ⇒ cells 臂（不是 c6，n>8192 判负）
    ('c4-d2f32-n16384-k32-ign', 16384, 16384, 2, 32, 6.0, 'f32', 1, 1, 1, 40, 0, 0, 0, 0, 0,
     {'cells': 1}),
    # ---- c3 形状：fp16、ignSame=0、k=32、m∈[512,2048] ⇒ **靠 `RadiusC3CellsTier` 才进 cells 臂**
    ('c3-d2f16-n16384-m768-k32', 16384, 768, 2, 32, 6.0, 'f16', 0, 1, 1, 40, 0, 0, 0, 0, 0,
     {'cells': 1}),
    # ---- c8：fp16、bx==1 ∧ by>1、k=20（k%8!=0）⇒ `RadiusSmallDirect` 的 anyK 档
    ('c8-d2f16-by4-m128-k20',    1024, 128, 2, 20, 3.0, 'f16', 0, 1, 4, 20, 0, 0, 1, 0, 0,
     {'us4': 1}),
    # ---- c1 / c7：D=3、m=75（每核 ≈3.75 条）、k=32（k%8==0 ⇒ fastW 档）
    ('c1-d3f32-m75-k32',         1024, 75, 3, 32, 3.0, 'f32', 0, 1, 1, 20, 0, 0, 1, 0, 0,
     {'us4': 1}),
    ('c7-d3f16-m75-k32',         1024, 75, 3, 32, 3.0, 'f16', 0, 1, 1, 20, 0, 0, 1, 0, 0,
     {'us4': 1}),
    # ---- 隐藏盲点：fp16 ∧ seg ∧ bx>1（v1931 的 `RadiusRunSegVec<DD,true>`）
    ('hid-d2f16-bx3by3-k16',     1024, 128, 2, 16, 3.0, 'f16', 0, 3, 3, 40, 0, 0, 0, 0, 0,
     {'seg': 1}),
]

# =====================================================================
# 1. 插桩点（只在 compose 时打到**测试 TU 的副本**上，包本体一个字节都不动）
# =====================================================================
PATCHES = [
    # c6 成功返回
    ("        PipeBarrier<PIPE_ALL>();\n        return true;\n    } else {\n        return false;",
     "        PipeBarrier<PIPE_ALL>();\n        ++v1965_c6hit;\n        return true;\n    } else {\n        return false;",
     'c6hit'),
    # RadiusSmallDirect 成功返回
    ("    SetFlag<HardEvent::MTE3_V>(0);\n    WaitFlag<HardEvent::MTE3_V>(0);\n    return true;\n}",
     "    SetFlag<HardEvent::MTE3_V>(0);\n    WaitFlag<HardEvent::MTE3_V>(0);\n    ++v1965_us4;\n    return true;\n}",
     'us4'),
    # cells 臂兑现
    ("            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }",
     "            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { ++v1965_cells; return; }",
     'cells'),
    # segvec 臂兑现
    ("        if (RadiusRunSegVec<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }",
     "        if (RadiusRunSegVec<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { ++v1965_seg; return; }",
     'seg'),
    # c6 的 y 逐查询标量兜底（`dmaYOk == false` 那一支）
    ("                } else {\n                    for (int32_t q = 0; q < (int32_t)nqb; ++q) {",
     "                } else {\n                    ++v1965_yfb;\n                    for (int32_t q = 0; q < (int32_t)nqb; ++q) {",
     'yfb'),
]


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    if vec:
        for old, new, name in PATCHES:
            cnt = core.count(old)
            assert cnt == 1, '插桩点 %s 命中 %d 次（应恰好 1）' % (name, cnt)
            core = core.replace(old, new)
    parts = [
        '// 自动生成，勿手改（build/v1965_all8/test_v1965.py）  %s  %s' % (PKG, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        'extern long long v1965_c6hit;',
        'extern long long v1965_us4;',
        'extern long long v1965_cells;',
        'extern long long v1965_seg;',
        'extern long long v1965_yfb;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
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
    log('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


# =====================================================================
# 2. 静态自检（P7）
# =====================================================================
def static_checks():
    ok = True
    files = ['op_kernel/radius.cpp', 'op_host/radius.cpp',
             'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
    tot = 0
    for rel in files:
        p = os.path.join(PKGDIR, rel.replace('/', os.sep))
        b = io.open(p, 'rb').read()
        tot += len(b)
        crlf = b.count(b'\r\n')
        cr = b.count(b'\r')
        mark = 'OK' if (crlf == 0 and cr == 0) else '*** CRLF/CR 污染 ***'
        if crlf or cr:
            ok = False
        log('  %-28s %7d B  \\r\\n=%d \\r=%d  %s' % (rel, len(b), crlf, cr, mark))
    log('  四文件合计 %d B (%.1f KB)  预算 390 KB ⇒ %s'
        % (tot, tot / 1024.0, 'OK' if tot < 390 * 1024 else '*** 超预算 ***'))
    if tot >= 390 * 1024:
        ok = False

    h1 = hashlib.md5(io.open(HOSTF, 'rb').read()).hexdigest()
    h2 = hashlib.md5(io.open(PHOST, 'rb').read()).hexdigest()
    log('  op_host/radius.cpp md5 %s  父包(%s) %s  ⇒ %s'
        % (h1, PARENT, h2, 'OK(字节相同)' if h1 == h2 else '*** 与父包不同 ***'))
    if h1 != h2:
        ok = False
    k1 = hashlib.md5(io.open(KERNEL, 'rb').read()).hexdigest()
    log('  op_kernel/radius.cpp md5 %s  (%d 行)' % (k1, io.open(KERNEL, encoding='utf-8').read().count('\n')))

    t = io.open(HOSTF, encoding='utf-8').read()
    m = re.search(r'currentWorkspace\s*\[\s*0\s*\]\s*=\s*([^;]+);', t)
    ws = m.group(1).strip() if m else '<未找到>'
    has_alloc = ('GetWorkspaceSizes(1)' in t.replace(' ', ''))
    log('  workspace[0] = %s  (GetWorkspaceSizes(1) 在场: %s)  ⇒ %s'
        % (ws, has_alloc, 'OK' if (ws.startswith('0') and has_alloc) else '*** 非 0 / 缺调用 ***'))
    if not (ws.startswith('0') and has_alloc):
        ok = False

    src = io.open(KERNEL, encoding='utf-8').read()
    syms = [
        ('RadiusC3CellsTier', 2),        # 定义 + 调用
        ('RadiusC6BuildOffsets', 2),
        ('RadiusC6BuildIdent', 3),
        ('RadiusQueryCellsLocal', 2),
        ('RadiusSmallEmitRow', 2),
        ('RadiusSmallDirect<DD, FP16>', 1),
        ('RadiusRunSegVec<DD, FP16>', 1),
        ('template <int DD, bool FP16>\n__aicore__ inline bool RadiusRunSegVec', 1),
    ]
    for s, minimum in syms:
        c = src.count(s)
        log('  符号 %-46s ×%d  (≥%d)  %s' % (s.replace('\n', ' ')[:46], c, minimum, 'OK' if c >= minimum else '*** 缺 ***'))
        if c < minimum:
            ok = False

    bad = []
    for i, line in enumerate(src.split('\n'), 1):
        if line.lstrip().startswith('//') or line.lstrip().startswith('*'):
            continue
        for mm in re.finditer(r'\(float\)\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)', line):
            name = mm.group(1)
            if name.startswith('int32_t') or name.startswith('int64_t') or name.startswith('float'):
                continue
            if name in ('i', 'j', 't', 'q', 'n', 'k', 'm', 'e', 'len', 'off', 'ch0', 'cnt'):
                if '(' in line[mm.end():mm.end() + 2] and 'int32_t' in line[mm.start():mm.end() + 12]:
                    continue
                bad.append((i, line.strip()[:90]))
            else:
                bad.append((i, line.strip()[:90]))
    log('  `(float)(<标识符>` 强转体检：%d 处可疑（已排除注释行）' % len(bad))
    for i, s in bad[:8]:
        log('     L%-5d %s' % (i, s))
    return ok, k1


# =====================================================================
# 3. 主循环
# =====================================================================
def run_col(exe, casef, out, bn, ofs, mode, small, xmis, ymis):
    p = subprocess.run([exe, casef, out, str(bn), str(ofs), str(mode),
                        str(small), str(xmis), str(ymis)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    err = p.stderr or ''
    ctr = {}
    for ln in err.split('\n'):
        if ln.startswith('C5 '):
            for it in ln[3:].split():
                k, v = it.split('=')
                ctr[k] = int(v)
    if p.returncode != 0:
        return None, ctr, err.strip()[-400:]
    with io.open(out, 'rb') as f:
        return f.read(), ctr, ''


def main():
    log('== v1965 八格破冰 · 本包专属门禁（2 列 × %d 用例）==  %s' % (len(CASES), PKG))
    log('-- P7 静态自检 --')
    sok, kmd5 = static_checks()
    log('-- 编译两列 --')
    exA = compose(False, 'REF')
    exB = compose(True, 'VEC')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, bx, by, bn, ofs, mode, small, xmis, ymis, need) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11
        half = 8 if d == 2 else 4
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=(ign != 0), dtype=dt,
                            seed=seed, same=False, bx=bx, by=by, half=half)
        REF.dump_case(c, CASEF)
        oA = os.path.join(OUTD, '%s.%s.bn%d.ofs%d.m%d.s%d.x%d.y%d.REF.txt'
                          % (PKG, name, bn, ofs, mode, small, xmis, ymis))
        oB = os.path.join(OUTD, '%s.%s.bn%d.ofs%d.m%d.s%d.x%d.y%d.VEC.txt'
                          % (PKG, name, bn, ofs, mode, small, xmis, ymis))
        rA, cA, eA = run_col(exA, CASEF, oA, bn, ofs, mode, small, xmis, ymis)
        rB, cB, eB = run_col(exB, CASEF, oB, bn, ofs, mode, small, xmis, ymis)
        if rA is None or rB is None:
            log('  %-27s 运行失败 REF=%s VEC=%s' % (name, eA, eB))
            bad += 1
            continue
        same = (rA == rB)
        note = ''
        if not same:
            lim = min(len(rA), len(rB))
            p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
            note = '  首个差异 @ offset %d' % p
            bad += 1
        cnote = []
        for kk, want in (need or {}).items():
            got = cB.get(kk, 0)
            good = (got >= want) if want > 0 else (got == want)
            cnote.append('%s=%d%s' % (kk, got, '' if good else '(预登记 %s ✗)' % ('≥%d' % want if want > 0 else '=%d' % want)))
            if not good:
                bad += 1
        log('  %-27s A==B: %-5s  VEC[%s]%s' % (name, same, ' '.join(cnote) or '-', note))
    # P5：每核负载自证
    log('-- P5 每核负载（q0 = m*bid/bn）--')
    for (name, n, m, d, k, r, dt, ign, bx, by, bn, ofs, mode, small, xmis, ymis, need) in CASES:
        if bn < 2:
            continue
        nqs = []
        for bid in range(bn):
            q0 = m * bid // bn
            q1 = m * (bid + 1) // bn
            nqs.append(max(0, q1 - q0))
        ssum = sum(nqs)
        nz = sum(1 for v in nqs if v > 0)
        ok = (ssum == m)
        log('  %-27s Σnq=%d m=%d ⇒ %s；有工作核 %d/%d；nq∈[%d,%d]；qb%%4!=0 的核 %d/%d'
            % (name, ssum, m, 'OK' if ok else '*** 不等 ***', nz, bn,
               min(nqs), max(nqs),
               sum(1 for bid in range(bn) if (m * bid // bn) % 4 != 0), bn))
        if not ok:
            bad += 1
    log('')
    log('RESULT: %s   (%d 个失败项 / 共 %d 用例)   内核 md5 %s'
        % ('PASS' if (bad == 0 and sok) else 'FAIL', bad, len(CASES), kmd5))
    with io.open(os.path.join(HERE, 'test_v1965.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if (bad == 0 and sok) else 1


sys.exit(main())
