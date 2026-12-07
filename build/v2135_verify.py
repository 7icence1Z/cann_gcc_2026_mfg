# -*- coding: utf-8 -*-
"""[v2135] 本包自建门（**不改任何既有脚本**：纯 monkeypatch 复用 + 一个 IO 重定向）。

验收对象：`ops/radius/v2135-us4-lowb-novs`（血统 `v2125-us4-c8unlock-div32`，T34 那一发）。
唯一变量：**`RadiusSmallDirect` 的 `DD == 2` 解交错**从「用户掩码模式 `GatherMask` + 256 字掩码表
`pmsk`」换成「官方**内置固定模式** `GatherMask`（`src1Pattern` = 1/2，Normal 模式，零掩码表）」。
⇒ 少 2 条 `Duplicate`(128 lane)、少 256 字 UB 表的写；`[nvu, al)` 毒尾顺序不变（必须在 `GatherMask` 之后）。

它做四件事：
  ① 复用 `build/v2125_verify.py`（静态门 / 入口矩阵 74 格）与 `build/v2122_verify.py`
     （29 用例矩阵 / 40 线程 CSR / us4 四格），把 PKG 指向 `v2135`，两个脚本源码一字不改；
  ② 把 `compile_tu` 读的桩 `build/v2098_us4/shim2098.h` **重定向**到
     `build/v2135_verify/_shim2135.h` = 原文 + 官方 pattern 重载（本目录 `_mk_shim.py` 生成）；
  ③ 新增 **v2135 唯一变量静态门**：机身里 `0x55555555`/`0xAAAAAAAA` 必须消失、pattern 调用必须在、
     `{1, greps, 8, 0}` 形参逐字在、D==3 仍是 3×`Gather`、`noinline` 5/5、B（host）与父包逐字节相同；
  ④ 跑：us4 四格（含 15/15 全核薄路覆盖）/ 40 线程 CSR / 入口矩阵 74 格 / 29 用例 × bn∈{1,40} = 58/58。

用法：python -X utf8 -B build/v2135_verify.py [--only0|--only1|--only3]
"""
import importlib.util
import io
import os
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
PKG = 'v2135-us4-lowb-novs'
PARENT = 'v2125-us4-c8unlock-div32'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
HOST = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host', 'radius.cpp')
TILH = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius_tiling.h')
PKERNEL = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp')
PHOST = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_host', 'radius.cpp')
SHIM_OLD = os.path.join(ROOT, 'build', 'v2098_us4', 'shim2098.h')            # v2122.compile_tu 硬编码用它
SHIM_NEW = os.path.join(ROOT, 'build', 'v2135_verify', '_shim2135.h')
SHIM2_OLD = os.path.join(ROOT, 'build', 'research', '2dtile', 'shim2dt.h')   # v2125.part2_entry 用 `ab.SHIM`
SHIM2_NEW = os.path.join(ROOT, 'build', 'v2135_verify', '_shim2dt_2135.h')
OUTD = os.path.join(ROOT, 'build', 'v2135_verify_out')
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
    """把 `compile_tu` / `read_txt(ab.SHIM)` 里读**冻结桩**的那几处重定向到本目录的扩版桩。
    只对给定绝对路径生效，其它调用原样透传 ⇒ 不改任何既有脚本、不改冻结文件。"""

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
v25.io = IORedirect(io, SHIM_MAP)     # 入口矩阵走 `ab.SHIM` = shim2dt.h，是**另一张**桩
v25.PKG, v25.KERNEL, v25.HOST, v25.TILH = PKG, KERNEL, HOST, TILH
v25.OUTD = os.path.join(OUTD, 'h2125')
# ⚠️ 不要动 v25.PARENT / PKER / PHOST：v2125_verify 的 4 条「父包…（血统核对）」项是拿
#   `本包(=KERNEL 指向的 v2135) vs 它的 PARENT` 逐条对照 `&63u / qa 8 档 / ze&7 / 没写 spin`，
#   而 v2135 的宿主血统正是 v2122（v2125 已把它们改成 32 B / {1,2,4} / ze&3 / 显式 spin=0）。
#   把 PARENT 改成 v2125 会让这 4 条"新形态存在"与"旧形态消失"同时为真 ⇒ 假 FAIL。
#   v2135 与 v2125 的逐字节关系由本脚本 0b（host/tiling 全等）与 `_prefire_check` 负责。

read_txt = v22.read_txt
strip_comments = v22.strip_comments
norm = v22.norm


def fun_body(ktc, i0):
    """从函数头做花括号配对，取**整个**函数体。
    为什么不用「下一个函数名」当右端：本仓 `RadiusRunRange` 出现在 `RadiusSmallDirect`
    **之前**（`find` 命中前一处）⇒ 切片为空，而"关键字不在空串里"这种否定式检查会**全部假通过**。"""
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


# ================================================================ 0) v2135 唯一变量静态门
def part0_var():
    print('=== 0) v2135 唯一变量静态门（DD==2 解交错：用户掩码表 → 内置固定模式）===')
    kt = read_txt(KERNEL)
    ktc = strip_comments(kt)
    pkt = read_txt(PKERNEL)
    pktc = strip_comments(pkt)
    hk = read_txt(HOST)
    hp = read_txt(PHOST)
    n = [0]

    def ck(desc, cond, extra=''):
        n[0] += 1
        print('  [%2d] %-58s %s %s' % (n[0], desc, 'OK' if cond else 'FAIL', extra))
        if not cond:
            fail('0 ' + desc)

    i0 = ktc.find('bool RadiusSmallDirect')
    body = fun_body(ktc, i0)
    pbody = fun_body(pktc, pktc.find('bool RadiusSmallDirect'))
    # ---- 0a 唯一变量：末制表符形态 ----
    ck('0a 父包 D==2 是**用户掩码模式**（0x55555555/0xAAAAAAAA + pmsk）',
       ('0x55555555' in pbody) and ('0xAAAAAAAA' in pbody) and ('pmsk' in pbody))
    ck('0a 本包机身里 0x55555555 / 0xAAAAAAAA 已消失',
       ('0x55555555' not in body) and ('0xAAAAAAAA' not in body))
    ck('0a 本包机身里 `pmsk` 只出现在声明行（不再被读写）',
       body.count('pmsk') <= 1, '出现 %d 次' % body.count('pmsk'))
    ck('0a 本包 D==2 用内置固定模式：`(uint8_t)1` / `(uint8_t)2`',
       'GatherMask(c0, raw, (uint8_t)1, false, 0u,' in body
       and 'GatherMask(c1, raw, (uint8_t)2, false, 0u,' in body)
    ck('0a `reduceMode = false`（Normal）+ `mask = 0u`（内置模式必须）',
       body.count(', false, 0u, {1, greps, 8, 0}') == 2)
    ck('0a `greps = (al * 2u) / 64u`（= al/32，∈[2,64]，与 `al%64==0` 恒相容）',
       'const uint8_t greps = (uint8_t)((al * 2u) / 64u);' in body)
    ck('0a 毒尾在两条 `GatherMask` **之后**（Normal 模式写满 `[0,al)`，顺序不能换）',
       body.find('Duplicate(c0[nvu8]') > body.find('(uint8_t)2, false'))

    # ---- 0b 没动的部分（逐条固定住，防越权）----
    ck('0b D==3 仍是 3×`Gather`（v1460 已判 -13.34 分，禁碰）', body.count('Gather(') == 3,
       'Gather 次数=%d' % body.count('Gather('))
    ck('0b 压实那 3 条 `GatherMask` 仍是掩码模式（`true, nvu`）', body.count('true, nvu,') >= 1)
    nl = re.findall(r'__attribute__\(\(noinline\)\)\)?\s+\w+\s+(\w+)\(', kt)
    ck('0b `noinline` 恰好 5 处（T35 拆它是负结果：c8 7.007→7.430）', len(nl) == 5, str(sorted(nl)))
    ck('0b host 与父包**逐字节相同**（B 一个数没动，见 NOTES §5 的 B 交叉表）', hk == hp)
    ck('0b 两个 tiling 头与父包逐字节相同',
       open(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius_tiling.h'), 'rb').read()
       == open(os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius_tiling.h'), 'rb').read()
       and open(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'tiling_key_radius.h'), 'rb').read()
       == open(os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'tiling_key_radius.h'), 'rb').read())

    # ---- 0c 提交面 ----
    tot = 0
    for r in ('op_kernel/radius.cpp', 'op_host/radius.cpp',
              'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        raw = open(os.path.join(ROOT, 'ops', 'radius', PKG, r), 'rb').read()
        tot += len(raw)
        ck('0c %s 无 CRLF / 无裸 CR（%d B）' % (r, len(raw)),
           raw.count(b'\r\n') == 0 and raw.count(b'\r') == 0)
    ck('0c 四文件合计 < 390 000 B', tot < 390000, '%d B' % tot)
    ck('0c 无 PRINTF / getenv', ('PRINTF' not in ktc) and ('getenv' not in ktc))

    # ---- 0d 桩：扩版必须真的被用到（否则语义门跑的是旧桩）----
    sh = io.open(SHIM_NEW, encoding='utf-8').read()
    sh2 = io.open(SHIM2_NEW, encoding='utf-8').read()
    ck('0d 扩版桩含 pattern 重载（`uint8_t src1Pattern`）',
       'inline void GatherMask(LocalTensor<T> dst, const LocalTensor<T> &src, uint8_t' in sh
       and 'inline void GatherMask(LocalTensor<T> dst, const LocalTensor<T> &src, uint8_t' in sh2)
    ck('0d 两条重定向目标都存在且同源（shim2098.h / shim2dt.h 原文在前缀里）',
       os.path.exists(SHIM_NEW) and os.path.exists(SHIM2_NEW)
       and sh.startswith(io.open(SHIM_OLD, encoding='utf-8').read()[:2000])
       and sh2.startswith(io.open(SHIM2_OLD, encoding='utf-8').read()[:2000]))
    ck('0d 重载都在 `}  // namespace AscendC` **之前**（否则 `LocalTensor` 未声明）',
       sh.find('uint8_t src1Pattern,') < sh.rfind('}  // namespace AscendC')
       and sh2.find('uint8_t src1Pattern,') < sh2.rfind('}  // namespace AscendC'))
    print('  0e 内核体积：本包 %d B / 父包 %d B（%+d B）'
          % (len(kt), len(pkt), len(kt) - len(pkt)))


def main():
    only = [a for a in sys.argv[1:]]
    part0_var()
    f0 = len(v25.FAILS)
    v25.part0_static()          # v2125 自己的 25 项静态门（host/入口/L3/spin），原样复用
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
        if v2132_patch():
            exeU = v22.compile_tu('us4_B_win', True, v22.DRV_US4)
            v22.part1_us4(exeU)
        return summary()
    print('\n=== 编译（scalar A / vector B / us4 / us4-全核）===')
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


def v2132_patch():
    """沿用 `build/v2132_verify.py` 挖出的门缺陷修法：`v2122` 的 us4 驱动把写窗口传成 `[0,n)`，
    而真实薄入口传 `[0, m*k)` ⇒ 未打补丁时 15 个核里只有 1 个真进薄路（`smOk=1/15`）。"""
    src = v22.DRV_US4
    cnt = src.count(', 0, n, 0, n, true)')
    if cnt == 0:
        fail('1 驱动补丁：`0, n, 0, n, true` 一处也没找到')
        return False
    v22.DRV_US4 = src.replace(', 0, n, 0, n, true)', ', 0, m * k, 0, m * k, true)')
    print('  驱动补丁：%d 处写窗口 `[0,n)` → `[0,m*k)`（薄路覆盖 1 核 → 全核）' % cnt)
    return True


def summary():
    allf = FAILS + v22.FAILS + v25.FAILS
    print('\n=== SUMMARY ===')
    if allf:
        print('RESULT: FAIL (%d)' % len(allf))
        for mm in allf[:25]:
            print('   - ' + str(mm)[:300])
        sys.exit(1)
    print('RESULT: PASS (v2135 唯一变量静态门 / 入口矩阵 74 格 / us4 四格 15/15 全核薄路 / '
          '40 线程 CSR / 29 用例 × bn=1,40 = 58/58)')
    sys.exit(0)


if __name__ == '__main__':
    main()
