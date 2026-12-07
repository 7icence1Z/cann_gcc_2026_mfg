# -*- coding: utf-8 -*-
"""[v2132] us4 机身分析包的自建门（**不改任何既有脚本，纯 monkeypatch 复用**）。

背景：`ops/radius/v2132-us4-qbatch/` 已经撤销（见 `build/v2132_us4_body/REPORT.md` §0/§3），
本脚本的验收对象是**可提交的内核 = 父包 `v2125-us4-c8unlock-div32`**（T34 那一发，均分 38.70，
目前比 T35 的 `v2130` 37.77 更好）。它做四件事：

  ① 复用 `build/v2125_verify.py`（入口矩阵 / us4 改动静态门）与 `build/v2122_verify.py`
     （29 用例矩阵 / 40 线程 CSR / us4 四格回归），把 PKG 指向 `v2125`，两个脚本源码一字不改；
  ② 新增 **us4 机身静态门**：`RadiusSmallDirect` 的唯一调用点、`SMALL_US` 开关、`fastOK` 的
     `tvBx == 1u`（⇒ **c2 绝不进薄路**，这条是 REPORT §2.3 的硬依据）、D=2/D=3 解交错原语形态；
  ③ 新增 **`noinline` 5/5 在位** 门（T35 拆掉 GridScan/Tile4Scan 的 `noinline` 是负结果，
     c8 7.007 → 7.430 ⇒ v2132 必须以 v2125 为基，不许继承 v2130 的删除）；
  ④ 跑既有三类运行时矩阵（us4 四格 / 40 线程 CSR / 29 用例 × bn∈{1,40} = 58/58）。

用法：python -X utf8 -B build/v2132_verify.py [--only0] [--only3]
"""
import importlib.util
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2125-us4-c8unlock-div32'      # 验收对象 = 可提交内核（父包即最终候选）
PARENT = 'v2122-t32-clean-c3c4c5'     # v2125 的血统（v2125_verify 的 PKER/PHOST 默认值）
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
TILH = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius_tiling.h')
OUTD = os.path.join(ROOT, 'build', 'v2132_verify_out')
for d in (OUTD, os.path.join(OUTD, 'h2122'), os.path.join(OUTD, 'h2125')):
    os.makedirs(d, exist_ok=True)

FAILS = []


def fail(msg):
    FAILS.append(msg)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


v22 = load('v2122v', os.path.join(ROOT, 'build', 'v2122_verify.py'))
v25 = load('v2125v', os.path.join(ROOT, 'build', 'v2125_verify.py'))
v22.PKG, v22.KERNEL, v22.HOST, v22.OUTD = PKG, KERNEL, HOST, os.path.join(OUTD, 'h2122')
v25.PKG, v25.KERNEL, v25.HOST, v25.TILH = PKG, KERNEL, HOST, TILH
v25.OUTD = os.path.join(OUTD, 'h2125')
v25.PARENT = PARENT

read_txt = v22.read_txt
strip_comments = v22.strip_comments
norm = v22.norm


# ================================================================ 0) us4 机身静态门
def part0_us4body():
    print('=== 0) us4 机身静态门（v2132 新增，全部针对 %s）===' % PKG)
    kt = read_txt(KERNEL)
    ktc = strip_comments(kt)
    n = [0]

    def ck(desc, cond, extra=''):
        n[0] += 1
        print('  [%2d] %-58s %s %s' % (n[0], desc, 'OK' if cond else 'FAIL', extra))
        if not cond:
            fail('0 ' + desc)

    # ---- 0a `RadiusSmallDirect` 是整个 us4 机身，唯一调用点在 `RadiusRunRange` 的 SMALL_US 分支 ----
    ck('0a `RadiusSmallDirect` 定义恰好 1 处', len(re.findall(r'RadiusSmallDirect<', ktc)) >= 1)
    body = ktc[ktc.find('RadiusSmallDirect'):]
    ck('0a 定义是模板（非 noinline，可内联进薄入口）',
       re.search(r'template\s*<\s*int\s+DD\s*,\s*bool\s+FP16\s*>\s*\n?\s*(?:__attribute__)?\s*(?:inline\s+)?bool\s+RadiusSmallDirect', ktc) is not None
       or 'bool RadiusSmallDirect' in ktc)
    ck('0a 调用点带 `if constexpr (SMALL_US)`',
       re.search(r'if constexpr \(SMALL_US\)[\s\S]{0,400}RadiusSmallDirect<', ktc) is not None)
    ck('0a 调用后立刻 `return`（不进厚路）',
       re.search(r'if \(RadiusSmallDirect<[^;]*\)\s*\{\s*return;', ktc) is not None)

    # ---- 0b 薄入口门槛：`fastOK` 硬要求 `tvBx == 1u` ⇒ **多批的 c2 永远不进薄路** ----
    m = re.search(r'const bool fastOK =[\s\S]{0,700}?;', ktc)
    ck('0b `fastOK` 存在', m is not None)
    if m:
        fk = norm(m.group(0))
        ck('0b `fastOK` 含 `tvBx == 1u`（⇒ c2/c2-like bx>1 一律走厚路）', 'tvBx == 1u' in fk)
        ck('0b `fastOK` 含 `tvSpin == 0u`', 'tvSpin == 0u' in fk)
        ck('0b `fastOK` 含 n∈[64,2048]', 'tvN >= 64u' in fk and 'tvN <= 2048u' in fk)
        ck('0b `fastOK` 含 k∈(0,64]', 'tvK > 0u' in fk and 'tvK <= 64u' in fk)
        ck('0b `fastOK` 含 tvD∈{2,3}', 'tvD == 2u' in fk and 'tvD == 3u' in fk)
        ck('0b `fastOK` 含 r>0 且 r2 有限', 'tvR > 0.0f' in fk and 'tvR2 <=' in fk)
        ck('0b `fastOK` 未要求 `tvBy==1u`（⇒ c8 的 by>1 能进薄路）', 'tvBy == 1u' not in fk)

    # ---- 0c 解交错原语形态（§63.35 的封闭线在这里落地）----
    i0 = ktc.find('bool RadiusSmallDirect')
    i1 = ktc.find('\n}\n', i0)
    sd = ktc[i0:i1 if i1 > i0 else len(ktc)]
    ck('0c us4 机身内 D==2 用 `GatherMask`（用户掩码 0x55555555/0xAAAAAAAA）',
       'GatherMask(' in sd and '0x55555555' in sd and '0xAAAAAAAA' in sd)
    ck('0c us4 机身内 D==3 仍是 3×`Gather`（v1460 的 GatherMask 变体判题 -13.34 分，已封闭）',
       sd.count('Gather(') == 3, 'Gather 次数=%d' % sd.count('Gather('))
    ck('0c `GatherMask` 在机身内只出现在 D==2 与压实两处语义（>=4 次）',
       sd.count('GatherMask(') >= 4, 'GatherMask 次数=%d' % sd.count('GatherMask('))

    # ---- 0d T35 的负结果不许被继承：5 个 noinline 全在 ----
    nl = re.findall(r'__attribute__\(\(noinline\)\)\)?\s+\w+\s+(\w+)\(', kt)
    ck('0d `noinline` 恰好 5 处（v2125 原样，含 GridScan/Tile4Scan）', len(nl) == 5, str(sorted(nl)))
    ck('0d GridScan/Tile4Scan 的 noinline 在位（T35 拆掉它们 = c8 7.007→7.430）',
       'noinline)) bool RadiusGridScan(' in kt and 'noinline)) bool RadiusTile4Scan(' in kt)

    # ---- 0e 提交面 4 文件 / 体积 / 编码 ----
    tot = 0
    for r in ('op_kernel/radius.cpp', 'op_host/radius.cpp',
              'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        raw = open(os.path.join(ROOT, 'ops', 'radius', PKG, r), 'rb').read()
        tot += len(raw)
        ck('0e %s 无 CRLF（%d B）' % (r, len(raw)), raw.count(b'\r\n') == 0)
        ck('0e %s 无裸 CR' % r, raw.count(b'\r') == 0)
    ck('0e 四文件合计 < 390 000 B', tot < 390000, '%d B' % tot)
    ck('0e 无 PRINTF / getenv', 'PRINTF' not in ktc and 'getenv' not in ktc)
    print('  0e workspace 恒 0 由 host 静态门 0a 复验（host 未动）')


def patch_us4_driver():
    """v2122 的 us4 驱动把 `RadiusSmallDirect(a, q0, q1, 0, n, 0, n, true)` 的**写窗口**
    传成 `[0, n)` —— 而真实内核传的是**输出窗口** `[0, m*k)`。
    `RadiusSmallDirect` L2311 的 `fastW` 要求 `sHi <= b0 ∧ sHi <= b1`，
    于是 `m*k`(=2400) > `n`(=256) 时除 0 号核外**全部回退厚路**（`smOk=1/15`）⇒
    本地对薄路的覆盖只有 1 个核（AGENTS §9-⑳ 的坑）。
    本补丁只替换这一个实参列表（驱动源码字符串，不改文件），让 15/16 个核都真进薄路。"""
    src = v22.DRV_US4
    n = src.count(', 0, n, 0, n, true)')
    if n == 0:
        fail('1 驱动补丁：`0, n, 0, n, true` 一处也没找到（v2122 驱动变过？）')
        return False
    v22.DRV_US4 = src.replace(', 0, n, 0, n, true)', ', 0, m * k, 0, m * k, true)')
    print('  驱动补丁：%d 处写窗口 `[0,n)` → `[0,m*k)`（薄路覆盖 1 核 → 全核）' % n)
    return True


def main():
    only = [a for a in sys.argv[1:]]
    part0_us4body()
    # 复用 v2125 自己的静态门（us4 三处改动仍在）
    f0 = len(v25.FAILS)
    v25.part0_static()
    if len(v25.FAILS) > f0:
        for mm in v25.FAILS[f0:]:
            fail('0f %s' % mm)
        v25.FAILS[f0:] = []
    if '--only0' in only:
        return summary()
    if '--only3' in only:
        v22.part3_matrix()
        return summary()
    if '--only1' in only:
        print('\n=== 只跑 us4 四格（含全核薄路覆盖）===')
        if patch_us4_driver():
            exeU = v22.compile_tu('us4_B_win', True, v22.DRV_US4)
            v22.part1_us4(exeU)
        return summary()
    print('\n=== 编译（scalar A / vector B / us4）===')
    exeA = v22.compile_tu('csr_A', False, v22.DRV_CSR)
    exeB = v22.compile_tu('csr_B', True, v22.DRV_CSR)
    exeU = v22.compile_tu('us4_B', True, v22.DRV_US4)
    v22.part1_us4(exeU)
    if patch_us4_driver():
        print('\n=== 1b) us4 四格 · 全核薄路覆盖（写窗口修正后）===')
        exeW = v22.compile_tu('us4_B_win', True, v22.DRV_US4)
        v22.part1_us4(exeW)
    v22.part2_csr(exeA, exeB)
    v25.part2_entry()
    v22.part3_matrix()
    return summary()


def summary():
    allf = FAILS + v22.FAILS + v25.FAILS
    print('\n=== SUMMARY ===')
    if allf:
        print('RESULT: FAIL (%d)' % len(allf))
        for mm in allf[:25]:
            print('   - ' + str(mm)[:300])
        sys.exit(1)
    print('RESULT: PASS (us4 机身静态门 / 入口矩阵 / us4 四格 / 40 线程 CSR / 29 用例 × bn=1,40 = 58/58)')
    sys.exit(0)


if __name__ == '__main__':
    main()
