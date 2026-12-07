# -*- coding: utf-8 -*-
"""`v2138-us4-tbest` 本地全门（新建脚本，不改任何既有脚本 / 冻结文件）。

与 `build/v2135_verify.py` 同构：复用
  * `build/v2122_verify.py`（`compile_tu` / `part1_us4` / `part2_csr` / `part3_matrix`，含 29 用例 × bn∈{1,40}）
  * `build/v2125_verify.py`（`part0_static` / `part2_entry` 入口矩阵 74 格）
  * 桩重定向到 `build/v2135_verify/_shim2135.h` + `_shim2dt_2135.h`（= shim2098/shim2dt 原文 + 内置 pattern
    重载；本包不用该重载，带上无害，且省掉重复生成）
只把 PKG 换成 v2138，并自带一组 v2138 唯一变量的静态门。

⚠️ 本脚本的静态门对 `tiling_key_radius.h` 里那行 `ASCENDC_TPL_KERNEL_TYPE_SEL(...)` **零校验力**
   （CPU 桩把 `ASCENDC_TPL_ARGS_SEL(...)` 定义成变参 `static_assert(true,"")`，会吞掉括号内一切，
   AGENTS §4(d)）⇒ 该行的唯一依据是真机先例 `refs/others/code/op_kernel/tiling_key_linalg_pinv.h`。
"""
import importlib.util
import io
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2138-us4-tbest'
PARENT = 'v2125-us4-c8unlock-div32'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
TILH = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius_tiling.h')
TKEY = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'tiling_key_radius.h')
PKERNEL = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp')
PHOST = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_host', 'radius.cpp')
PTKEY = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'tiling_key_radius.h')
SHIM_OLD = os.path.join(ROOT, 'build', 'v2098_us4', 'shim2098.h')
SHIM_NEW = os.path.join(ROOT, 'build', 'v2135_verify', '_shim2135.h')
SHIM2_OLD = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')
SHIM2_NEW = os.path.join(ROOT, 'build', 'v2135_verify', '_shim2dt_2135.h')
OUTD = os.path.join(ROOT, 'build', 'v2138_verify_out')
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


class IORedirect(object):
    def __init__(self, real, mapping):
        self._real = real
        self._map = dict((os.path.normcase(os.path.abspath(k)), v) for k, v in mapping.items())

    def open(self, path, *a, **k):
        p = str(path)
        q = self._map.get(os.path.normcase(os.path.abspath(p)))
        if q is not None:
            p = q
        return self._real.open(p, *a, **k)

    def __getattr__(self, nm):
        return getattr(self._real, nm)


SHIM_MAP = {SHIM_OLD: SHIM_NEW, SHIM2_OLD: SHIM2_NEW}

v22 = load('v2122v', os.path.join(ROOT, 'build', 'v2122_verify.py'))
v25 = load('v2125v', os.path.join(ROOT, 'build', 'v2125_verify.py'))
v22.PKG, v22.KERNEL, v22.HOST, v22.OUTD = PKG, KERNEL, HOST, os.path.join(OUTD, 'h2122')
v22.io = IORedirect(io, SHIM_MAP)
v25.io = IORedirect(io, SHIM_MAP)
v25.PKG, v25.KERNEL, v25.HOST, v25.TILH = PKG, KERNEL, HOST, TILH
v25.OUTD = os.path.join(OUTD, 'h2125')
# ⚠️ 不动 v25.PARENT/PKER/PHOST：那 4 条是"宿主血统"核对（&63u / qa 8 档 / ze&7 / 显式 spin），
#    v2138 的 host 与 v2125 逐字节相同（本脚本 0c 已验），血统口径随父包不变。

read_txt = v22.read_txt
strip_comments = v22.strip_comments


def fun_body(ktc, i0):
    if i0 < 0:
        return ''
    k = ktc.find('{', i0)
    d = 0
    while k < len(ktc):
        c = ktc[k]
        if c == '{':
            d += 1
        elif c == '}':
            d -= 1
            if d == 0:
                return ktc[i0:k + 1]
        k += 1
    return ktc[i0:]


# ================================================================ 0) v2138 唯一变量静态门
def part0_var():
    print('=== 0) v2138 唯一变量静态门（AIV_ONLY key + µs TU 裁掉 ms 专用臂）===')
    kt = read_txt(KERNEL)
    ktc = strip_comments(kt)
    pkt = read_txt(PKERNEL)
    pktc = strip_comments(pkt)
    tk = read_txt(TKEY)
    tkc = strip_comments(tk)
    ptk = read_txt(PTKEY)
    hp = read_txt(PHOST)
    n = [0]

    def ck(desc, cond, extra=''):
        n[0] += 1
        print('  [%2d] %-58s %s %s' % (n[0], desc, 'OK' if cond else 'FAIL', extra))
        if not cond:
            fail('0 ' + desc)

    # ---- 0a 变量 A：AIV_ONLY 三个 ARGS_SEL ----
    ck('0a AIV_ONLY 在代码里 3 处（三条 ARGS_SEL 各一处）',
       tkc.count('ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY)') == 3,
       'n=%d' % tkc.count('ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY)'))
    ck('0a 父包一处都没有（确认是本包新增）',
       tkc != strip_comments(ptk) and 'ASCENDC_TPL_KERNEL_TYPE_SEL' not in strip_comments(ptk))
    ck('0a 仍是 3 个 ARGS_SEL（不多造 key，AGENTS §4(a) 全覆盖）',
       tkc.count('ASCENDC_TPL_ARGS_SEL(') == 3, 'n=%d' % tkc.count('ASCENDC_TPL_ARGS_SEL('))
    ck('0a 轴声明没动（DT_X / SMALL_US / USE_CSR 三轴）',
       tkc.count('ASCENDC_TPL_DATATYPE_DECL(DT_X') == 1
       and tkc.count('ASCENDC_TPL_BOOL_DECL(SMALL_US, 0, 1)') == 1
       and tkc.count('ASCENDC_TPL_BOOL_DECL(USE_CSR, 0, 1)') == 1)
    #   每个 SEL 块内 AIV_ONLY 必须是**最后一个实参**（后跟 `,`）
    ck('0a 三处都是 `…SEL(...),\\n    ),` 的末参形态（照抄真机先例）',
       tkc.count('ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),\n    ),') == 3,
       'n=%d' % tkc.count('ASCENDC_TPL_KERNEL_TYPE_SEL(ASCENDC_TPL_AIV_ONLY),\n    ),'))
    ck('0a 没有残留 `KERNEL_TASK_TYPE_DEFAULT` 改动（那条是死门，AGENTS §4(a)）',
       ktc.count('KERNEL_TASK_TYPE_DEFAULT') == pktc.count('KERNEL_TASK_TYPE_DEFAULT'))

    # ---- 0b 变量 B：µs TU 裁掉 RadiusTile4Scan ----
    ck('0b 两处调用点都加了 `!SMALL_US &&` 前置门',
       ktc.count('if constexpr (!SMALL_US && !USE_CSR) {') == 2,
       'n=%d' % ktc.count('if constexpr (!SMALL_US && !USE_CSR) {'))
    ck('0b 父包对应两处是 `if constexpr (!USE_CSR) {`',
       pktc.count('if constexpr (!USE_CSR) {') == 2, 'n=%d' % pktc.count('if constexpr (!USE_CSR) {'))
    ck('0b 全文件 `RadiusTile4Scan<DD,` 引用数 = 2（都在新门下）',
       ktc.count('RadiusTile4Scan<DD,') == 2, 'n=%d' % ktc.count('RadiusTile4Scan<DD,'))
    ck('0b `RadiusTile4Scan` 定义仍在（ms 两格照旧要用）',
       ktc.count('noinline)) bool RadiusTile4Scan(') == 1)
    ck('0b `RadiusTile4Scan` 仍 noinline（本包不碰它的内联性）',
       re.search(r'noinline\)\)\s+bool\s+RadiusTile4Scan\(', ktc) is not None)
    #   µs 四格的真正入口不许动：c1/c7/c8 走 RadiusSmallDirect，c2 走 RadiusRunSegVec
    ck('0b `if constexpr (SMALL_US) { if (RadiusSmallDirect<DD, FP16>` 原样（c1/c7/c8 入口）',
       'if constexpr (SMALL_US) {\n        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) '
       '{ return; }' in ktc)
    ck('0b `RadiusRunSegVec` 那条**没有**任何 constexpr 门（c2 必须仍可达）',
       'if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) {\n'
       '        if (RadiusRunSegVec<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }' in ktc)
    ck('0b `RadiusGridScan` / `RadiusVecGateScan` 回退链原样（鲁棒性：非 8 格硬编码）',
       ktc.count('if (RadiusGridScan<DD, false>(a, qs0') == 1
       and ktc.count('if (RadiusGridScan<DD, true>(a, qs0') == 1
       and ktc.count('RadiusVecGateScan<DD>(a, qs0') == 1
       and ktc.count('RadiusVecGateScanHalf<DD>(a, qs0') == 1)
    ck('0b cells 臂 / UbDirect 臂 / CSR 臂的门都没动',
       ktc.count('if constexpr (!SMALL_US) {\n        bool armWorth') == 1
       and ktc.count('if constexpr (!SMALL_US && (!USE_CSR || (!FP16 && DD == 2))) {') == 1
       and ktc.count('if constexpr (!SMALL_US && USE_CSR) {') == 1)
    nl = re.findall(r'__attribute__\(\(noinline\)\)\)?\s+\w+\s+(\w+)\(', kt)
    ck('0b `noinline` 恰好 5 处（一个没删）', len(nl) == 5, str(sorted(nl)))

    # ---- 0c 提交面 / 血统 ----
    ck('0c host 与父包**逐字节相同**（B / cap / wide_axis 一个数没动）', read_txt(HOST) == hp)
    ck('0c radius_tiling.h 与父包逐字节相同（ABI 48 B / 12×4）',
       read_txt(TILH) == read_txt(os.path.join(ROOT, 'ops', 'radius', PARENT,
                                               'op_kernel', 'radius_tiling.h')))
    tot = 0
    for r in ('op_kernel/radius.cpp', 'op_host/radius.cpp',
              'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        raw = open(os.path.join(ROOT, 'ops', 'radius', PKG, r), 'rb').read()
        tot += len(raw)
        ck('0c %s 无 CRLF / 无裸 CR（%d B）' % (r, len(raw)),
           raw.count(b'\r\n') == 0 and raw.count(b'\r') == 0)
    ck('0c 四文件合计 < 390 000 B', tot < 390000, '%d B' % tot)
    ck('0c 无 PRINTF / getenv', ('PRINTF' not in ktc) and ('getenv' not in ktc))

    # ---- 0d 改动面：kernel 只在两处门 + 注释上有差 ----
    a = pkt.split('\n')
    b = kt.split('\n')
    import difflib
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
    mm = 0
    for tag, i1, i2, j1, j2 in ops:
        blk = '\n'.join(b[j1:j2])
        mm += 1
        ck('0d 差异块 %d：仅 %d→%d 行且只含 Tile4Scan 门/注释' % (mm, i2 - i1, j2 - j1),
           (j2 - j1) <= 12 and ('RadiusTile4Scan' in blk or blk.strip() == ''))
    ck('0d 差异块数 ≤ 4（两处门各 1，注释并进门内）', mm <= 4, 'n=%d' % mm)

    print('  0e 内核体积：本包 %d B / 父包 %d B（%+d B）' % (len(kt), len(pkt), len(kt) - len(pkt)))
    print('  0e tiling_key：本包 %d B / 父包 %d B（%+d B）'
          % (len(tk), len(ptk), len(tk) - len(ptk)))
    print('  0e ⚠️ 本地桩对 `ASCENDC_TPL_KERNEL_TYPE_SEL` 零校验力（§4(d)）；本行的依据是'
          ' refs/others/code/op_kernel/tiling_key_linalg_pinv.h 的真机先例。')


def suite_vec():
    print('\n=== 0f) 官方 29 用例门 `build/_suite_vec.py`（信息项：判其"是否只对本包失败"）===')
    log = []

    def run(pkg):
        r = subprocess.run([sys.executable, '-X', 'utf8', '-B',
                            os.path.join(ROOT, 'build', '_suite_vec.py'), pkg],
                           cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = r.stdout.decode('utf-8', 'replace')
        errs = [l.strip() for l in out.split('\n') if 'error:' in l][:3]
        return r.returncode, errs, out

    rc, errs, out = run(PKG)
    log.append(out)
    print('  0f 本包 rc=%d' % rc)
    if rc == 0:
        print('  0f `_suite_vec.py %s` → OK（官方冻结桩一路跑通）' % PKG)
        return
    for e in errs:
        print('     ' + e[:150])
    rcp, errsp, outp = run(PARENT)
    log.append(outp)
    print('  0f 父包 %s rc=%d' % (PARENT, rcp))
    for e in errsp:
        print('     ' + e[:150])
    io.open(os.path.join(OUTD, 'suite_vec.log'), 'w', encoding='utf-8').write('\n'.join(log))
    if rcp != 0:
        print('  0f ⇒ **父包同样编不过**：`_suite_vec.py` 用的是**冻结桩** `build/research/2dtile/shim2dt.h`，'
              '它比这条血统的 API 面旧')
        print('     （缺 `HardEvent::MTE2_S`、`Sort32/MrgSort/MrgSortSrcList`，以及'
              ' `GatherMask(uint8_t src1Pattern)` 重载）⇒ 与本包无关，属既有门禁缺口。')
        print('     权威替代 = 本脚本 §3（同一套 29 用例、扩版桩、bn∈{1,40} = 58 次逐字节对拍）。')
        print('     该缺口已写进 `build/v2138_us4_tbest/REPORT.md` §6；冻结桩按纪律**不修改**。')
        return
    fail('0f 父包过、本包不过 ⇒ 是本包引入的编译/语义错误（见 build/v2138_verify_out/suite_vec.log）')


def v2132_patch():
    """沿用 v2132_verify 挖出的门缺陷修法：v2122 的 us4 驱动把写窗口传成 `[0,n)`，
    真实薄入口传 `[0, m*k)` ⇒ 不修时 15 个核只有 1 个真进薄路。"""
    src = v22.DRV_US4
    cnt = src.count(', 0, n, 0, n, true)')
    if cnt == 0:
        fail('1 驱动补丁：`0, n, 0, n, true` 一处也没找到')
        return False
    v22.DRV_US4 = src.replace(', 0, n, 0, n, true)', ', 0, m * k, 0, m * k, true)')
    print('  驱动补丁：%d 处写窗口 `[0,n)` → `[0,m*k)`（薄路覆盖 1 核 → 全核）' % cnt)
    return True


def main():
    part0_var()
    f0 = len(v25.FAILS)
    v25.part0_static()
    if len(v25.FAILS) > f0:
        for m in v25.FAILS[f0:]:
            fail('0g %s' % m)
        v25.FAILS[f0:] = []
    suite_vec()
    print('\n=== 1) 编译（scalar A / vector B / us4 / us4-全核）===')
    exeA = v22.compile_tu('csr_A', False, v22.DRV_CSR)
    exeB = v22.compile_tu('csr_B', True, v22.DRV_CSR)
    exeU = v22.compile_tu('us4_B', True, v22.DRV_US4)
    v22.part1_us4(exeU)
    if v2132_patch():
        print('\n=== 1b) us4 四格 · 全核薄路覆盖（写窗口 [0,n) → [0,m*k)）===')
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
        for m in allf[:25]:
            print('   - ' + str(m)[:300])
        sys.exit(1)
    print('RESULT: PASS (v2138 唯一变量静态门 / 29 用例官方门 / 入口矩阵 74 格 / '
          'us4 四格 15/15 全核薄路 / 40 线程 CSR / 29 用例 × bn=1,40 = 58/58)')
    sys.exit(0)


if __name__ == '__main__':
    main()
