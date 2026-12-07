# -*- coding: utf-8 -*-
"""v1981 私有入口级测试：**从 `__global__ radius()` 入口**跑 `bn=20`（µs 四格判题拓扑）。

## 为什么必须建这一份
本地五道门（`_suite_vec` / `_suite_cells` / `_suite_seg` / `v1032_pc` / `_prefire_check`）
**只抽 `[CORE-BEGIN]..[CORE-END]` 的原文、只调 `RadiusRunRange`/`RadiusCell*`**，
`__global__ radius()` 的入口快路（`fastOK` + `RadiusSmallDirect`）**一次都不会被调用**
（`_suite_vec` 里 `m75-k64-n256` 那两条走的是 CORE 内的标量/向量两列，不是入口实例）。
⇒ 本包改的 `RadiusSmallDirect` 在那五道门里**覆盖率为 0**。

## 本测试做的四件事（每件都是"五门看不见"的性质）
  ① **A==B 逐字节**：A = 父包 `v1978-all8-clean`（旧 `GatherMask` + 魔数链 + `DataCopyPad` 写回），
     B = 本包 `v1981-us4-pipesplit`（新标量 ctz + 标量 GM 写回）。两者喂**同一份**用例。
  ② **命中计数**：两份 kernel 的**编译副本**都在同一处（`RadiusSmallDirect` 体首 / 过闸之后）注入
     `++g_probe_call/g_probe_hit[GetBlockIdx()]` ⇒ 证明"20/20 核真的进了这条快路"，
     而不是"输出碰巧一样但走的是 `Process()` 原路"。A 侧也必须 20/20，否则 ① 比的不是两个小核。
  ③ **对齐前提**：入口闸要求 `x & 31 == 0` 与 `out & 63 == 0`，而 `std::vector::data()` 在
     Windows 上不保证 ⇒ `drv1981.cpp` 先把 x/y 复制到 32 B 对齐缓冲、把输出块抬到 256 B 对齐。
     **不做这一步，两包都会整块落回 `Process()`，命中数恒 0（这就是 v1978 那份测试看不见命中的原因）。**
  ④ **golden 对拍**：`REF.golden(c, {'excl': 'attr'})`（first-K 扫描序 / 空槽 `(-1,-1)` /
     `ignore_same_index` 剔全局 `j == i`）+ 未写哨兵 `-123456789` 计数为 0。

用法: python -B build/v1981_us4/test_v1981.py
"""
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys
import time
import zlib

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG_B = 'v1981-us4-pipesplit'
PKG_A = 'v1978-all8-clean'
GXX = r'C:\mingw64\bin\g++.exe'

spec = importlib.util.spec_from_file_location(
    'ab', os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
REF = ab.REF

# 探针注入点：两份 kernel 里**逐字存在且唯一**的两处
ANCH_SIG = ('RadiusSmallDirect(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n'
            '                                         int64_t a0, int64_t b0, int64_t a1, int64_t b1) {')
ANCH_SA = '    static_assert(uEnd <= 188u * 1024u, "RadiusSmallDirect UB overflow");'

# ---- 用例矩阵：c1/c7 画像（m=75、bn=20、k<64、nq∈{3,4}），逐条压一个不同的分支 ----
#   ⚠️ `half` 是 `ab.cloud()` 的**格点半宽**（坐标落在 [-half/2, half/2] 的 0.5 格点上），
#   它和 `r` 一起决定命中密度。第一版矩阵全用父包测试的 `half=400` ⇒ 格点间距 ≈25 ≫ r=0.2
#   ⇒ **六条用例全是"零命中"**，`A==B` 只剩"空槽 -1 写对没写对"这一件事（等于没测）。
#   这一版按 `hits/查询` 反解（numpy 直接算 golden，见 §非空洞断言）：
#     half=8 + r=2.0(2D/3D) ⇒ 每查询 10~30 个命中、**填不满 K**（走完掩码后补 -1，且大量字全零）
#     half=2 + r=1.0         ⇒ 每查询 31 个命中、**中途填满 K**（字内提前 break）
#   `fill` = 右侧末槽非 -1 的查询数（75 为满）。
#   name, n, m, d, k, r, dtype, ign, half, same
CASES = [
    # n=256：al=256 ⇒ Tb=16 ⇒ 整核 1 批。稀疏 10 命中/查询 ⇒ 永不填满，掩码多数整字为 0
    ('c1-n256-sparse-k32-d3',    256, 75, 3, 32, 2.0, 'f32', False, 8,  False),
    # n=256 稠密 31 命中/查询、k=32 ⇒ 59/75 条查询中途填满（`cnt == kk` 提前停）
    ('c1-n256-dense-k32-d3',     256, 75, 3, 32, 1.0, 'f32', False, 2,  False),
    # n=777 非 64 倍数 ⇒ 尾 lane [777, 832) 必须被 GRID_FAR 压住；32 命中/查询 < k=64
    ('c1-n777-sparse-k64-d3',    777, 75, 3, 64, 2.0, 'f32', False, 8,  False),
    # fp16 + D=2：Cast 后再 Gather；31 命中/查询、k=32 ⇒ 67/75 填满
    ('c7-n1024-dense-k32-d2-f16', 1024, 75, 2, 32, 1.0, 'f16', False, 8, False),
    # al=2048 ⇒ Tb=2 ⇒ **nbat=2**（掩码 ping-pong + S_V/V_S 各两次），34 命中/查询、k=64 填不满
    ('c7-n2048-sparse-k64-d2-f16', 2048, 75, 2, 64, 0.5, 'f16', False, 8, False),
    # ⚠️ `ignore_same_index` 唯一能让标量 `idx == qi` **真的执行**的形态：`n == m` 同一片点云
    #   （`same=True`）。不同点云时"两个随机点恰好同下标同位"概率 ≈ 75/4913 ⇒ 实测一遍下来
    #   一次都没发生（第一版本测试就是这样：golden(ign=1) 与 golden(ign=0) 逐字节相同）。
    #   本条：n=m=75、half=4、r=1.5 ⇒ 492 命中、43/75 填满、ign 差异 264 槽。
    ('c1-n75-same-ign-k8-d3',     75, 75, 3,  8, 1.5, 'f16', True,  4,  True),
    # 不同点云 + ign：走"题意允许但基本不触发剔除"的那一支（只比 golden，不断言差异）
    ('c7-n777-ign-k8-d3-f16',    777, 75, 3,  8, 1.0, 'f16', True,  8,  False),
]

BN = 20          # µs 四格的判题拓扑（§4(b)）


def compose(pkg, tag, probe):
    """生成 TU 并（必要时）编译。**exe 有 md5 戳缓存**：源文件/命令行没变就跳过编译。

    ⚠️ 首跑一次 -O0 编译约 7.4 s/TU（shim + 228 KB kernel 的模板实例化很重），
    两份 TU 并行 ⇒ 首跑 ≈ 8~9 s、复跑 ≈ 0.2 s。`-O0` 与 `-O1` 语义相同（golden 逐字节对拍）。
    """
    with io.open(os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h'),
                 encoding='utf-8') as f:
        shim = f.read()
    with io.open(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'),
                 encoding='utf-8', newline='') as f:
        ksrc = f.read()
    ksrc = ksrc.replace('HardEvent::MTE2_S', 'HardEvent::MTE2_V')   # 本地 shim 已知缺口
    if probe:
        for anch, ins in (
            (ANCH_SIG, '\n    extern int g_probe_call[64];\n'
                       '    ++g_probe_call[(int)GetBlockIdx()];'),
            (ANCH_SA,  '\n    extern int g_probe_hit[64];\n'
                       '    ++g_probe_hit[(int)GetBlockIdx()];'),
        ):
            assert ksrc.count(anch) == 1, '%s 里锚点不唯一: %s' % (pkg, anch[:40])
            ksrc = ksrc.replace(anch, anch + ins)
    kpath = os.path.join(HERE, '_kernel_%s.cpp' % tag)
    with io.open(kpath, 'w', encoding='utf-8', newline='\n') as f:
        f.write(ksrc)
    parts = [ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#ifndef FPGATE_LAND\n#define FPGATE_LAND 8\n#endif',
             shim,
             'using namespace AscendC;\n',
             # 探针数组的定义。**必须放匿名命名空间里**：kernel 的 `[CORE-BEGIN]` 之后就是
             # `namespace { ... }`（radius.cpp L52），所以函数体内那句 `extern int g_probe_hit[64];`
             # 实际绑定到 `(anonymous namespace)::g_probe_hit`；同名全局定义会链接不上
             # （实测 ld: undefined reference to `(anonymous namespace)::g_probe_hit`）。
             # 同一 TU 内的匿名命名空间会合并 ⇒ 这里定义即可；drv1981.cpp 的非限定查找也找得到。
             'namespace { int g_probe_call[64]; int g_probe_hit[64]; }\n',
             '#define RADIUS_HAVE_VEC 1\n',
             '#include "%s"\n' % kpath.replace('\\', '/'),
             '#include "%s"\n' % os.path.join(HERE, 'drv1981.cpp').replace('\\', '/')]
    tu_text = '\n'.join(parts)
    tu = os.path.join(HERE, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write(tu_text)
    exe = os.path.join(HERE, '_test1981_%s.exe' % tag)
    cmd = [GXX, '-O0', '-std=c++17', '-w', '-o', exe, tu,
           '-I', os.path.join(ROOT, 'build', 'v1978_all8', 'inc'),
           '-I', os.path.join(ROOT, 'tools'),
           '-I', os.path.join(ROOT, 'build', 'research', '2dtile'),
           '-I', os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel')]
    if probe:
        cmd.insert(2, '-DV1981_PROBE')
    stamp = os.path.join(HERE, '_stamp_%s.txt' % tag)
    sig = hashlib.md5((tu_text + '|' + ' '.join(cmd)).encode('utf-8')).hexdigest()
    if os.path.exists(exe) and os.path.exists(stamp):
        with io.open(stamp, encoding='utf-8') as f:
            if f.read().strip() == sig:
                return exe, sig, stamp, None
    return exe, sig, stamp, subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                             stderr=subprocess.PIPE, text=True,
                                             encoding='utf-8', errors='replace')


def run(exe, name, args):
    p = subprocess.run([exe] + args, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return p.returncode, (p.stderr or '')


def main():
    t0 = time.time()
    # 两份 TU **并行**编译（互不依赖）；有 md5 戳缓存时直接复用 exe。
    jobs = [compose(PKG_A, 'A', True), compose(PKG_B, 'B', True)]
    exeA, exeB = jobs[0][0], jobs[1][0]
    fresh = 0
    for exe, sig, stamp, proc in jobs:
        if proc is None:
            continue
        out, err = proc.communicate()
        if proc.returncode != 0:
            sys.stderr.write((out or '') + (err or ''))
            raise SystemExit('编译失败: %s' % os.path.basename(exe))
        with io.open(stamp, 'w', encoding='utf-8', newline='\n') as f:
            f.write(sig + '\n')
        fresh += 1
    print('  TU 就绪：新编 %d 份 / 复用缓存 %d 份（%.1f s）'
          % (fresh, 2 - fresh, time.time() - t0))

    bad = 0
    for (name, n, m, d, k, r, dt, ign, half, same) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        exp = REF.golden(c, {'excl': 'attr'})
        # ---- 非空洞断言：先证这条用例**有命中**，否则 A==B 只等于"空槽写对了" ----
        arr = exp.reshape(2, m, k)
        hits = int((arr[1] != -1).sum())
        fill = int((arr[1][:, k - 1] != -1).sum())
        fails = []
        if hits == 0:
            fails.append('用例零命中（空洞用例）')
        if ign and same:
            # `ignore_same_index` 必须真的改变结果，否则"剔自身"那行等于没执行
            _nm2, c0 = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt,
                                  seed=seed, same=same, half=half)
            if (REF.golden(c0, {'excl': 'attr'}) == exp).all():
                fails.append('ign=1 与 ign=0 结果相同（剔除分支未被执行）')
        cpath = os.path.join(HERE, '_c_%s.txt' % name)
        REF.dump_case(c, cpath)
        oA = os.path.join(HERE, '_oA_%s.txt' % name)
        oB = os.path.join(HERE, '_oB_%s.txt' % name)
        rcA, errA = run(exeA, name, [cpath, oA, str(BN), '1', 'A', '0'])
        rcB, errB = run(exeB, name, [cpath, oB, str(BN), '1', 'A', '0'])
        if rcA != 0:
            fails.append('A rc=%d' % rcA)
        if rcB != 0:
            fails.append('B rc=%d' % rcB)

        def probe(err):
            mt = re.search(r'PROBE call=(\d+) hit=(\d+) hitCores=(\d+) bn=(\d+)', err)
            return tuple(int(x) for x in mt.groups()) if mt else None

        pA, pB = probe(errA), probe(errB)
        if pA is None or pB is None:
            fails.append('缺 PROBE 行')
        else:
            if pA[2] != BN:
                fails.append('A 命中核 %d/%d' % (pA[2], BN))
            if pB[2] != BN:
                fails.append('B 命中核 %d/%d' % (pB[2], BN))

        bA = bB = b''
        if rcA == 0:
            with open(oA, 'rb') as f:
                bA = f.read()
        if rcB == 0:
            with open(oB, 'rb') as f:
                bB = f.read()
        same_ab = (bA == bB and len(bA) > 0)
        if not same_ab:
            fails.append('A!=B')

        # golden（B 侧；A==B 已保证两侧同值）
        diff = nz = -1
        if rcB == 0:
            got = REF.load_out(oB)
            if got.shape != exp.shape:
                fails.append('形状 %s!=%s' % (got.shape, exp.shape))
            else:
                diff = int((got != exp).sum())
                nz = int((got == -123456789).sum())
                if diff != 0:
                    fails.append('golden 差 %d' % diff)
                if nz != 0:
                    fails.append('漏写 %d' % nz)
        ok = not fails
        if not ok:
            bad += 1
        print('  %-26s 命中=%-5d 填满=%-2d/75 A==B:%-5s hitA=%s hitB=%s 差=%-3d 漏=%-3d %s'
              % (name, hits, fill, 'True' if same_ab else 'False',
                 ('%d/%d' % (pA[2], BN)) if pA else '-',
                 ('%d/%d' % (pB[2], BN)) if pB else '-',
                 diff, nz, 'PASS' if ok else 'FAIL ' + '; '.join(fails)))
    print('')
    print('RESULT: %s   (%d/%d 不一致, 总耗时 %.1f s)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES), time.time() - t0))
    return 0 if bad == 0 else 1


sys.exit(main())
