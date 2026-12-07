# -*- coding: utf-8 -*-
"""[v2130] 本地门禁：把 v2122_verify.py / v2125_verify.py 两套 harness **原样**指向本包。

两个被复用的脚本（一字未改）：
  build/v2122_verify.py  —— 29 用例矩阵 / 40 线程真同步 CSR / us4 四格回归 / TU 组合器
  build/v2125_verify.py  —— 静态门（3 处 us4 改动的新旧形态）/ 入口级 radius() 矩阵 / 算术模型
本脚本只做三件事：
  ① 改它们的 KERNEL/HOST/TILH/OUTD/PKG 全局（monkeypatch，不改文件）；
  ② 重写 part0（v2122 的 0b 断言 `kAny == false` 存在，本包把它删了 ⇒ 必须换成本包的形态断言）；
  ③ 把 CSR_CASES 里两行 kW 期望从 CSR 改成 FB（本包把 v2114 的 kW 扩展删了，见 NOTES.md §4）。

用法：python -X utf8 -B build/v2130_verify.py [--only0] [--only2] [--only3] [--only4]
"""
import importlib.util
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2130-clean-slim-us4'
PARENT = 'v2122-t32-clean-c3c4c5'
REF = 'v2102-c3-csr-unlock'          # T26：形状门 / host csr_shaped 的血统参照
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
TILH = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius_tiling.h')
OUTD = os.path.join(ROOT, 'build', 'v2130_verify_out')
OUT22 = os.path.join(OUTD, 'h2122')
OUT25 = os.path.join(OUTD, 'h2125')
for d in (OUTD, OUT22, OUT25):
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
# ---- 指向本包（两个 harness 的源码一字不改）----
v22.PKG, v22.KERNEL, v22.HOST, v22.OUTD = PKG, KERNEL, HOST, OUT22
v25.PKG, v25.KERNEL, v25.HOST, v25.TILH, v25.OUTD = PKG, KERNEL, HOST, TILH, OUT25
v25.PARENT = PARENT                       # PKER/PHOST 在 import 时按默认 PARENT 求值 ⇒ v2122 正好是父包
v25.PARENT = PARENT

read_txt = v22.read_txt
strip_comments = v22.strip_comments
norm = v22.norm
slice_between = v22.slice_between


# ================================================================ 0) 静态门
def part0_static():
    print('=== 0) 静态门：血统 / 本包形态 / 死码已删 ===')
    kt = read_txt(KERNEL)
    ktc = strip_comments(kt)
    htc = strip_comments(read_txt(HOST))
    kref = strip_comments(read_txt(os.path.join(ROOT, 'ops', 'radius', REF, 'op_kernel', 'radius.cpp')))
    n = [0]

    def ck(desc, cond, extra=''):
        n[0] += 1
        print('  [%2d] %-56s %s %s' % (n[0], desc, 'OK' if cond else 'FAIL', extra))
        if not cond:
            fail('0 ' + desc)

    # ---- 0a host `csr_shaped` 与 T26 逐字相同（us4 未动形状门）----
    a = slice_between(htc, 'const bool kW_h', 'const uint32_t USE_CSR')
    b = slice_between(strip_comments(read_txt(os.path.join(ROOT, 'ops', 'radius', REF, 'op_host', 'radius.cpp'))),
                      'const bool kW_h', 'const uint32_t USE_CSR')
    ck('0a host `csr_shaped` 与 %s 逐字同形' % REF, a is not None and b is not None and norm(a) == norm(b),
       '%d B' % len(norm(a)) if a else '')

    # ---- 0b kernel 形状门（= T26 那组；本包已把 v2114 的 `kAny` 附加许可整块删掉）----
    ck('0b `kAny` 已删（v2122 里它是 `const bool kAny = false;`）',
       'kAny' not in ktc and 'const bool kAny' in strip_comments(read_txt(os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp'))))
    gates = [
        ('n 下界 4096', 'if (a.n < 4096) { return false; }', 'a.n < 4096 || a.m > 131072'),
        ('m 上界 131072', 'if (a.m > 131072) { return false; }', 'a.n < 4096 || a.m > 131072'),
        ('m 下界 (kW?1024:512)', 'if (a.m < (kW ? (int64_t)1024 : (int64_t)512)) { return false; }',
         'a.m < (kW ? (int64_t)1024 : (int64_t)512)'),
        ('kW 档 k in [9,31] ∧ n<=8192',
         'if (!((DD == 2) && !FP16 && a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192)) { return false; }',
         'a.k >= 9 && a.k <= 31 && a.n >= 4096 && a.n <= 8192'),
        ('!kW 档 k 下界/上界',
         'else if (((((DD == 2) && FP16) ? (a.k < 16) : (a.k < 32))) || a.k > 2048) {',
         '? (a.k < 16) : (a.k < 32)'),
    ]
    for nm, txt, txt_ref in gates:
        ck('0b 形状门「%s」在' % nm, norm(txt) in norm(ktc))
        ck('0b 形状门「%s」= %s 同形' % (nm, REF), norm(txt_ref) in norm(kref))
    print('  （%s 把 n/m 合写成 `a.n < 4096 || a.m > 131072`；本包沿用 v2122 的拆两条，语义等价）' % REF)
    ck('0b `n > 16777216` 冗余门已删（被 8388608 完全覆盖）',
       'a.n > 16777216' not in ktc and 'a.n > 8388608' in ktc)

    # ---- 0c 死码已删（halo 档 / kW 扩展搜索 / kScal / qInO0）----
    for tok in ('haloG', 'useHalo', 'HALO_GP', 'htB', 'pSH', 'kScal', 'qInO0', 'RADIUS_ROWSCAL',
                'gHO', 'gHC', 'qxInO1', 'cnInO1', 'pSE'):
        ck('0c 死码 `%s` 已清零' % tok, tok not in ktc)
    for tok in ('haloG', 'kScal', 'qInO0'):        # 血统：v2122 里确实有
        ck('0c 血统：v2122 里 `%s` 在' % tok,
           tok in strip_comments(read_txt(os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp'))))

    # ---- 0d kW 放置搜索退回 T26 单发式 ----
    ck('0d 放置搜索是单发式（`ciEnd = kW ? 1 : 5`）', 'const int32_t ciEnd = kW ? 1 : 5;' in ktc)
    ck('0d 三层扩展残留（hiEnd/siEnd/qsEnd）已清零',
       not re.search(r'\b(hiEnd|siEnd|qsEnd|qsMin|stBc|hO1c)\b', ktc))
    ck('0d T26 单发式公式在', norm('const uint64_t a1 = f16s ? hB : 0ull;') in norm(ktc))

    # ---- 0e noinline 只剩 3 个（GlobalCSR / UbDirect / QueryCells）----
    nl = re.findall(r'__attribute__\(\(noinline\)\)\s+\w+\s+(\w+)\(', kt)
    ck('0e noinline 恰好 3 处', len(nl) == 3, str(nl))
    ck('0e noinline 保留在 GlobalCSR/UbDirect/QueryCells',
       set(nl) == {'RadiusGlobalCSR', 'RadiusUbDirect', 'RadiusQueryCells'}, str(sorted(nl)))
    ck('0e GridScan/Tile4Scan 已去 noinline',
       'noinline)) bool RadiusGridScan(' not in kt and 'noinline)) bool RadiusTile4Scan(' not in kt)

    # ---- 0f us4 三处改动仍在（复用 v2125 的静态门）----
    v25_fails = len(v25.FAILS)
    v25.part0_static()
    if len(v25.FAILS) > v25_fails:
        for m in v25.FAILS[v25_fails:]:
            fail('0f %s' % m)
        v25.FAILS[v25_fails:] = []

    # ---- 0g 行数 / 字节账 ----
    for tag, p in (('v2102', REF), ('v2122', PARENT), ('v2130', PKG)):
        f = os.path.join(ROOT, 'ops', 'radius', p, 'op_kernel', 'radius.cpp')
        raw = open(f, 'rb').read()
        print('  0g %-6s op_kernel/radius.cpp = %7d B / %5d 行  md5=%s'
              % (tag, len(raw), raw.count(b'\n') + 1, __import__('hashlib').md5(raw).hexdigest()))
    print('  0g 源码总量（4 文件，判据 < 390 000 B）：%d B'
          % sum(len(open(os.path.join(ROOT, 'ops', 'radius', PKG, r), 'rb').read())
                for r in ('op_kernel/radius.cpp', 'op_host/radius.cpp',
                          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h')))


# ================================================================ CSR 期望表补丁
def patch_csr_cases():
    """v2122 的 25 行里有两行依赖 v2114 的 kW 扩展（k=9/12 ∧ m=4096 ⇒ 只有 si=1+kScal 才装得下）。
    本包把该扩展删了 ⇒ 这两行按 T26 行为必须**干净回退**（40 核一致 ok=0），期望改成 FB。"""
    new = []
    for row in v22.CSR_CASES:
        name = row[0]
        if name in ('c6-k12-kw', 'c6-k9-kw'):
            row = row[:10] + (0, 'FB')   # 第 11 列 exp_csr=0，第 12 列 kind='FB'
        new.append(row)
    v22.CSR_CASES = new


def main():
    only = [a for a in sys.argv[1:]]
    part0_static()
    if '--only0' in only:
        return summary()
    if '--only3' in only:
        v22.part3_matrix()
        return summary()
    patch_csr_cases()
    print('\n=== 编译（scalar A / vector B / us4）===')
    exeA = v22.compile_tu('csr_A', False, v22.DRV_CSR)
    exeB = v22.compile_tu('csr_B', True, v22.DRV_CSR)
    exeU = v22.compile_tu('us4_B', True, v22.DRV_US4)
    v22.part1_us4(exeU)
    v22.part2_csr(exeA, exeB)
    if '--only2' in only:
        return summary()
    v25.part2_entry()
    v22.part3_matrix()
    return summary()


def summary():
    allf = FAILS + v22.FAILS + v25.FAILS
    print('\n=== SUMMARY ===')
    if allf:
        print('RESULT: FAIL (%d)' % len(allf))
        for m in allf[:25]:
            print('   - ' + str(m)[:300])
        sys.exit(1)
    print('RESULT: PASS (静态门 / 入口矩阵 / us4 / 40 线程 CSR / 29 用例 × bn=1,40 全绿)')
    sys.exit(0)


if __name__ == '__main__':
    main()
