# -*- coding: utf-8 -*-
"""v2155-csr-fold-vec 独立复核（本包自建，不是常设门禁）。

为什么必须自建 —— 常设门禁 `build/_suite_vec.py` 对**本包改动零覆盖**：
  ① `build/research/2dtile/drv.cpp` L91 调的是 `RadiusRunRange<DD, FP16>(a)`，
     而 `radius.cpp` L3332 的签名是 `template <int DD, bool FP16, bool SMALL_US = false,
     bool USE_CSR = false>` ⇒ 驱动**恒传 USE_CSR=false** ⇒ `RadiusGlobalCSR` 整段被
     `if constexpr (!USE_CSR)` 编译掉 ⇒ 29 用例一次也进不了 CSR 臂。
  ② 同一驱动**从不设置** `a.bn` / `a.bid`（`RadiusCoreArgs` 里两者默认 0），
     而 `RadiusGlobalCSR` 第一句就是 `if (a.seg || a.bn != 40) return false;` ⇒ 即使
     传了 USE_CSR=1 也会在第 1 行掉头。
  ③ `a.o0` 由 `std::vector<int64_t>` 的 `data()+64` 给出，最小分配粒度只有 16 B ⇒
     L3953 `((uint64_t)a.o0 & 63u) != 0` 会随机掉头。
⇒ 本脚本在**生成的 TU 文本里**（不改任何冻结文件）把这三处补齐：
      a.bn = bn; a.bid = bid;      // 判题拓扑
      64 B 对齐的 o0/o1 视图
      RadiusRunRange<DD, FP16, false, true>(a);   // 强制走 CTR 档（c4/c5/c3 的判题路由）

四列对拍（每列独立编译，同一份用例文件）：
  A = 本包，**不定义** RADIUS_HAVE_VEC           ⇒ 出厂逐查询标量链
  B = 本包，RADIUS_HAVE_VEC + USE_CSR=1          ⇒ CSR 臂 + 本包的「三平面按块向量合并」
  C = 同 B，但把点侧读回改成 `cid+1`（**故意改坏**）⇒ 活性反证：C 必须 ≠ B
  D = 基线包 v2136，RADIUS_HAVE_VEC + USE_CSR=1  ⇒ 改前基线（逐字节 == B 才算无回归）

判据（全部满足才 PASS）：
  1) 每个用例 B == A                                   （唯一变量不改语义）
  2) 每个用例 B == D                                   （相对基线包零回归）
  3) D→B 的 UB 标量访问计数**确实下降**（`get`/`set`），下降量与本包声称的
     「每点省 1 次读 + 1 次写（D=2）/ 2 次读 + 1 次写（D=3），每查询同（仅 c4f 档）」
     在量级上吻合 ⇒ 证明新路真被执行（否则计数字节全同 = 这门是空门）
  4) 至少一个用例 C ≠ B                                （活性反证）
  5) `STAT` 里每核跑满 40 块（`bn=40`，AGENTS §9 ⑳：门禁全跑 bn=1 时该分支零覆盖）

用法：python -B build\\v2155_verify.py [-v] [用例名过滤]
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
OUTD = os.path.join(HERE, '_v2155')

PKG_NEW = 'v2155-csr-fold-vec'
PKG_BASE = 'v2136-c2-thin-unlock'

VERBOSE = '-v' in sys.argv
ONLY = [a for a in sys.argv[1:] if not a.startswith('-')]

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


# ===== 驱动补丁：把常设门禁的三个盲点补上（只在生成文本里改，不动 drv.cpp） =====
DRV_SUBS = [
    # (旧, 新, 说明) —— 每条必须恰好命中一次
    ('std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
     'std::vector<int64_t> big((size_t)(2 * E + 2 * PAD + 8), 424242);',
     '多留 8 个 int64 给 64 B 对齐'),
    ('__gm__ int64_t *o0 = big.data() + PAD;',
     'const size_t aoff = ((size_t)8u - (((size_t)(void *)big.data()) & (size_t)7u)) & (size_t)7u;\n'
     '    int64_t *alb = big.data() + (ptrdiff_t)aoff;\n'
     '    __gm__ int64_t *o0 = alb + PAD;',
     'L3953/L3954 要求 o0/o1 64 B 对齐'),
    ('if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {',
     'if (alb[(size_t)t] != 424242 || alb[(size_t)(2 * E + PAD + t)] != 424242) {',
     'canary 跟到对齐视图'),
    ('for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
     'for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = alb[(size_t)(PAD + t)]; }',
     '落盘跟到对齐视图'),
    ('        RadiusRunRange<DD, FP16>(a);',
     '        a.bn = bn;                      // 门禁盲点②：驱动从不设 bn/bid\n'
     '        a.bid = bid;\n'
     '        // 门禁盲点①：`RadiusGlobalCSR` 的调用点根本不在 RadiusRunRange 里，而在\n'
     '        //   KernelRadius::Process 的 CSR 臂（radius.cpp L5460-5479）。驱动直接调\n'
     '        //   RadiusRunRange ⇒ 任何人都够不到 CSR 臂。这里按 L5460-5479 原样复刻。\n'
     '        bool csr = false;\n'
     '        if (FP16) {\n'
     '            if ((a.k & 7) == 0) {\n'
     '                csr = (DD == 2) ? RadiusGlobalCSR<2, true>(a, RadiusCsrNoSync{})\n'
     '                                : RadiusGlobalCSR<3, true>(a, RadiusCsrNoSync{});\n'
     '            }\n'
     '        } else {\n'
     '            if (DD == 2) {\n'
     '                csr = RadiusGlobalCSR<2, false>(a, RadiusCsrNoSync{});\n'
     '            } else if ((a.k & 7) == 0) {\n'
     '                csr = RadiusGlobalCSR<3, false>(a, RadiusCsrNoSync{});\n'
     '            }\n'
     '        }\n'
     '        if (csr) { ++g_csr_hit; }\n'
     '        if (bid + 1 == bn) { fprintf(stderr, "CSRHIT %lld/%lld\\n", g_csr_hit, (long long)bn); }\n'
     '        if (!csr) { RadiusRunRange<DD, FP16>(a); }',
     '补 bn/bid + 按 entry 原样复刻 CSR 优先路由'),
    # ===== CSR 臂专属：`syncAll()` 协议的「两趟执行」等价化（本次新发现的第 4 个盲点）=====
    #   为什么必须两趟：阶段 3 的 40 核直方图归约是**真跨核协议**——
    #     ① 每核把本核原始直方图写到 `gPH/gQH[bid*C]`；② syncAll；③ 每核只算 8 格列分片，
    #     把 40 行读进来算「每核专属前缀 + 总和」，原地写回 `gPH/gQH[r*C + c0]`；④ syncAll#2b；
    #     ⑤ 每核只读 row0(tot) 与本核 row(bid*C)。
    #   本机驱动是 `for bid = 0..39` **顺序**调整个 kernel ⇒ 核 0 跑到 ③ 时，核 1..39 的原始直方图
    #   还没写（`big` 里是毒值 424242 ⇒ 浮点大数 ⇒ `(int32_t)` = INT_MIN ⇒ 池散列指针 -2^31 ⇒ SIGSEGV）。
    #   ⇒ 两趟：第 1 趟把 40 份原始直方图写全（结果先不管），第 2 趟协议数据全就位。
    #   **等价性依据**：每核原始直方图只由本核点区间决定，两趟**逐位相同**；第 2 趟每核在 L4290 重写
    #   自己的原始直方图后才进阶段 3 ⇒ 读到的 40 行与真机 sync 后的值逐位一致。输出行只写不读
    #   （全文件只有 gO0/gO1 的 DataCopyPad 写，无读），池/平面每核入口重建 ⇒ 两趟幂等。
    ('    for (int64_t bid = 0; bid < bn; ++bid) {',
     '    for (size_t z0 = 0; z0 < (size_t)(2 * E); ++z0) { alb[(size_t)PAD + z0] = 0; }  // 毒值 -> 0（协议缓冲初值）\n'
     '    for (int64_t cpass = 0; cpass < 2; ++cpass)\n'
     '    for (int64_t bid = 0; bid < bn; ++bid) {',
     'CSR 臂需要两趟（跨核直方图协议）+ 输出区先清零'),
    ('        if (bid + 1 == bn) { fprintf(stderr, "CSRHIT %lld/%lld\\n", g_csr_hit, (long long)bn); }',
     '        if (bid + 1 == bn) { fprintf(stderr, "CSRHIT %lld/%lld (pass %lld)\\n",\n'
     '                                  g_csr_hit - (cpass ? bn : 0), (long long)bn, (long long)cpass); }',
     'CSRHIT 按趟分账'),
]

# 活性反证：把点侧「按块向量算出的 cid」故意算错（gx -> gx-1）⇒ 直方图/散列落点整体错位。
#   选「缩小」方向而不选「放大」：cid 只会变小 ⇒ 恒在 [0, C) 内，不会把桩的 cAcc 写到界外，
#   保证 C 列是「算出不同的值」而不是「堆被写坏」。
#   这行末尾 10 个空格与查询侧（L4306，16 缩进 + 6 空格）不同 ⇒ 文本唯一，sub_once 会校验。
MUT_SUBS = [
    ('            Muls(cidPY, cidPY, (float)(int32_t)gx, (uint32_t)len);          PipeBarrier<PIPE_V>();',
     '            Muls(cidPY, cidPY, (float)(int32_t)((gx > 1) ? (gx - 1) : gx), (uint32_t)len);          PipeBarrier<PIPE_V>();',
     '点侧 cid 用 gx-1（故意改坏，仅 C 列）'),
]


# 冻结 shim 的 HardEvent 枚举缺 CSR 臂用到的几个（枚举不能"扩展"，只能在生成的 TU 文本里补）
SHIM_SUBS = [
    ('MTE3_S = 8 };',
     'MTE3_S = 8, MTE2_S = 9, S_MTE2 = 10, MTE1_V = 11, V_MTE1 = 12 };',
     'HardEvent 补 MTE2_S/S_MTE2/MTE1_V/V_MTE1'),
]


def sub_once(text, old, new, what):
    n = text.count(old)
    if n != 1:
        raise SystemExit('驱动/内核补丁命中 %d 次（要求 1）：%s' % (n, what))
    return text.replace(old, new, 1)


def build_tu(pkg, tag, vec, csr, mutate):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    if mutate:
        for old, new, what in MUT_SUBS:
            core = sub_once(core, old, new, what)
    if csr:
        for old, new, what in DRV_SUBS:
            drv = sub_once(drv, old, new, what)
    ext = ''
    if vec:
        with io.open(os.path.join(HERE, '_v2155_shim_sort.h'), encoding='utf-8') as f:
            ext = f.read()
        for old, new, what in SHIM_SUBS:
            shim = sub_once(shim, old, new, what)
    parts = [
        '// 自动生成，勿手改（build/v2155_verify.py）  %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        ext,   # 冻结 shim 缺的 Sort32/MrgSort/MrgSortSrcList/Cast(int32<-float)
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：出厂标量链（无 RADIUS_HAVE_VEC）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    print('  编译 OK: %s_%s.exe' % (pkg, tag))
    return exe


# 用例矩阵：全部 bn=40（判题拓扑）、单批（!seg）、n>=4096、m>=512、k 为 8 的倍数
#   —— 全部满足 L3917–L3964 的 CSR 准入门，c4/c5/c3 三格的判题形状都在里面。
#   d=2/f32（c4 档）k=64 与 k=32、d=2/f16（c3 档）k=64、d=3/f16（c5 档）k=32/64；
#   每档各一「稀疏 r=6.0（≈3~6 命中/查询）」与一「稠密 r=20.0/K 顶满」。
CASES = [
    # name                   n      m      d  k    r     dtype ign same half
    ('c4-d2-f32-k64-sparse', 32768, 8192, 2, 64, 6.0,  'f32', False, False, 400),
    ('c4-d2-f32-k64-dense', 32768, 8192, 2, 64, 20.0, 'f32', False, False, 100),
    ('c4-d2-f32-k32-sparse', 32768, 8192, 2, 32, 6.0,  'f32', False, False, 400),
    ('c4-d2-ign-same-k32',   8192,  8192, 2, 32, 6.0,  'f32', True,  True,  400),
    ('c3-d2-f16-k64-sparse', 32768, 8192, 2, 64, 6.0,  'f16', False, False, 400),
    ('c5-d3-f16-k32-sparse', 57344, 4096, 3, 32, 6.0,  'f16', False, False, 400),
    ('c5-d3-f16-k32-dense', 57344, 4096, 3, 32, 20.0, 'f16', False, False, 100),
    ('c5-d3-f16-k64-sparse', 57344, 4096, 3, 64, 6.0,  'f16', False, False, 400),
]


def diff_at(a, b):
    lim = min(len(a), len(b))
    for t in range(lim):
        if a[t] != b[t]:
            return t
    return lim if len(a) != len(b) else -1


def main():
    cases = [c for c in CASES if (not ONLY) or (c[0] in ONLY)]
    print('== v2155 独立复核：%d 用例 × 4 列（bn=40 强制 CSR 档）==' % len(cases))
    exA = build_tu(PKG_NEW, 'A', vec=False, csr=False, mutate=False)
    exB = build_tu(PKG_NEW, 'B', vec=True, csr=True, mutate=False)
    exC = build_tu(PKG_NEW, 'C', vec=True, csr=True, mutate=True)
    exD = build_tu(PKG_BASE, 'D', vec=True, csr=True, mutate=False)

    bad = 0
    live = 0
    print('')
    print('  %-22s %-10s %-6s %-6s %-6s %-6s %-11s %-11s' % (
        '用例', 'CSR(B/D)', 'B==A', 'B==D', 'C!=B', 'A瓦', 'get(D->B)', 'set(D->B)'))
    print('  ' + '-' * 92)
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        if ONLY and name not in ONLY:
            continue
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        outs, stats = {}, {}
        hits = {}
        for tag, exe in (('A', exA), ('B', exB), ('C', exC), ('D', exD)):
            o = os.path.join(OUTD, '%s.%s.%s.txt' % (PKG_NEW, name, tag))
            raw, err = ab.run(exe, c, o, bn=40)
            if raw is None:
                print('  %-22s 运行失败 %s: %s' % (name, tag, err[:300]))
                bad += 1
                outs[tag] = None
                continue
            outs[tag] = ab.toks(raw)
            stats[tag] = ab.parse_stat(err)
            mm = re.search(r'CSRHIT (\d+)/(\d+)', err or '')
            hits[tag] = '%s/%s' % (mm.group(1), mm.group(2)) if mm else '-'
        if outs.get('A') is None or outs.get('B') is None or outs.get('D') is None \
                or outs.get('C') is None:
            continue
        dA, dB, dC = diff_at(outs['B'], outs['A']), diff_at(outs['B'], outs['D']), \
            diff_at(outs['C'], outs['B'])
        if dA >= 0:
            bad += 1
        if dB >= 0:
            bad += 1
        if dC >= 0:
            live += 1
        sB, sD = stats['B'], stats['D']
        dg = sD.get('get', 0) - sB.get('get', 0)
        ds = sD.get('set', 0) - sB.get('set', 0)
        print('  %-22s %-10s %-6s %-6s %-6s %-6s %-11s %-11s' % (
            name, hits['B'] + ':' + hits['D'],
            'OK' if dA < 0 else 'DIFF',
            'OK' if dB < 0 else 'DIFF',
            'live' if dC >= 0 else 'DEAD',
            'Y' if dA < 0 else 'N',
            '%+d' % dg, '%+d' % ds))
        if hits['B'] not in ('40/40',):
            print('      !! B 列 CSR 臂未被 40 个块全部吃下（%s）⇒ 本行对机制零信息' % hits['B'])
            bad += 1
        if VERBOSE:
            print('      STAT B: %s' % sB)
            print('      STAT D: %s' % sD)
        # 判据 3：D->B 必须真降（每点/每查询各省标量读与写）
        npt_tot = n
        want_set = npt_tot + (m if (d == 2 and dt == 'f32') else 0)
        if ds < 0.5 * want_set:
            print('      !! 计数未按预期下降（期望 <= -%d，实得 %+d）⇒ 新路可能没被执行'
                  % (want_set // 2, ds))
            bad += 1
    print('')
    print('  活性反证(C!=B) 用例数 = %d / %d' % (live, len(cases)))
    if live == 0:
        bad += 1
    print('RESULT: %s   (%d 项不合格)' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


sys.exit(main())
