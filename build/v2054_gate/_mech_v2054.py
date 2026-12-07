# -*- coding: utf-8 -*-
"""[_mech_v2054] µs4 唯一变量「机制真执行」的判定（AGENTS §9 ⑳ 的硬要求）。

`suite_us4_sort.py` 只证明"输出逐字节不变"；它**不告诉你新分支跑没跑过**
（先例：`v1231-idrow` 七门全绿但新向量写只真跑 2/37 条；`v1290-qtile8` 七门全绿而机制 0 次）。
本脚本用**差分探针**把"跑没跑"变成可判定的读数：

  三份 `T` 列可执行（`T` = `RadiusRunRange<DD,FP16,true>` = 判题机上那个 `SMALL_US == true` 实例）：
    PAR   = 血统 `v2053-t6-combo`
    NEW   = 本包 `v2054-us4-ycast`
    PROBE = 本包 + 一行**投毒**：在新 `Cast` 之后 `Adds(rawYf, rawYf, 1000.0f, ynd)`
  判据：
    ① `NEW == PAR`   —— 语义不动（本包该证的）；
    ② `PROBE != NEW` —— 新分支**真的执行了、而且它的结果被下游用了**
       （若该用用例根本没进 `RadiusSmallDirect`、或 `yUb` 闸关掉，投毒行不执行 ⇒ `PROBE == NEW`）。

  ⚠️ 为什么不用 `STAT vec` 计数：`shim2dt.h` 的 `Cast(LocalTensor<float>, const LocalTensor<half>&, …)`
     重载**不** `++g_n_vec`（只有 `Cast(float<-int32)` 那一条自造的桩会）⇒ 差分恒 0，那个口径是瞎的。
  ⚠️ 探针只活在 `build/v2054_gate/_probe/`（**不在 `ops/` 里**），永不进提交。

入口闸（`radius.cpp` L2755-2766）决定了哪些形状真能进臂：`n ∈ [64,2048]` ∧ `0 < k <= 64` ∧
`kk % 8 == 0`（`RadiusRunRange` 这一支 `entryFull = false`）∧ `nq <= 16`（`kk8 == kk` 支的容量闸）∧ `r > 0`
⇒ 本脚本一律 `k = 32, n = 448`（判题 c1/c7 的 TP1 画像 `M·K = 2400`）；`bn = 1` 时 `nq = m = 75 > 16`
⇒ 必 decline（负对照）。

用法: python -X utf8 -B build\v2054_gate\_mech_v2054.py
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
BUILD = os.path.join(ROOT, 'build')
OUTD = os.path.join(HERE, '_mech')
PROBE = os.path.join(HERE, '_probe')
os.makedirs(OUTD, exist_ok=True)
os.makedirs(PROBE, exist_ok=True)

spec = importlib.util.spec_from_file_location(
    'ab2dt', os.path.join(BUILD, 'research', '2dtile', 'ab2dt.py'))
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# ---- 排序族补桩：逐字复制 `build/v2035_us4_body/suite_us4_sort.py` L145-192 的拼法 ----
with io.open(os.path.join(BUILD, 'v1997_sort32', 'shim1997.h'), encoding='utf-8', newline='') as _f:
    _s32 = _f.read()
_i = _s32.index('// [v1932] 排序族桩')
_j = _s32.index('Cast 三族补充')
_CAST2 = '\n'.join([
    'inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode rm, int32_t count) {',
    '    ++g_n_vec; (void)rm;',
    '    for (int32_t i = 0; i < count; ++i) { dst.p[i] = (float)src.p[i]; }',
    '}',
]) + '\n'
_sb = _CAST2 + _s32[_i:_j]
for _pat in ('static long long g_n_sort32 = 0;', 'static long long g_n_sort32_cal = 0;',
             'static long long g_n_mrgsort = 0;', 'static long long g_viol = 0;'):
    _sb = _sb.replace(_pat, _pat.replace('static ', 'static thread_local '))
_sb += """
template <typename T, bool isSetMask = true>
inline void MrgSort(const LocalTensor<T> &dst, const MrgSortSrcList<T> &srcList,
                    const uint16_t elementCountList[4], uint32_t sortedNum[4],
                    uint16_t validBit, uint8_t repeatTimes) {
    MrgSort4Info p;
    for (int32_t k = 0; k < 4; ++k) { p.elementLengths[k] = elementCountList[k]; }
    p.validBit = validBit; p.repeatTimes = repeatTimes; p.ifExhaustedSuspension = false;
    MrgSort<T>(dst, srcList, p);
    for (int32_t k = 0; k < 4; ++k) { sortedNum[k] = elementCountList[k]; }
}
"""
SORT_STUB = ('\n// ---- [v2035] 排序族桩 ----\nnamespace AscendC {\n'
             'template <typename T>\n'
             'inline long long ShimUbOff(const LocalTensor<T> &t) {\n'
             '    return (long long)(reinterpret_cast<const char *>(t.p)'
             ' - reinterpret_cast<const char *>(g_vec_ub));\n'
             '}\n' + _sb + '\n}\n')
with io.open(ab.SHIM, encoding='utf-8') as _f:
    SORT_SHIM = _f.read() + SORT_STUB


def probe_kernel(pkg, kind):
    """本包 kernel 的副本 + 一条探针（只在 build/ 里，永不进提交）。

    kind='poison'：在新 `Cast` 之后补 `Adds(rawYf, rawYf, 1000.0f, ynd)`。
        `shim2dt.h` 的 `Adds` **会** `++g_n_vec`（`Cast(half→float)` 不会）⇒ 这一行同时给出
        ①输出差分 ②`STAT vec` 计数差分，两个独立信号。
    kind='enter'：在 `RadiusSmallDirect` 函数体第一行插 `return true;`（声明"我处理了"却一个槽都不写）
        ⇒ 输出必然变化 ⇔ 该函数**真的被调用过**（用来区分"臂没进" vs "进了但闸关"）。
    """
    src = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    txt = io.open(src, encoding='utf-8', newline='').read()
    if kind == 'poison':
        anchor = '        Cast(rawYf, rawYh, RoundMode::CAST_NONE, (int32_t)ynd);\n'
        assert txt.count(anchor) == 1, '找不到唯一的 Cast 锚点（%d）' % txt.count(anchor)
        txt = txt.replace(anchor, anchor +
                          '        Adds(rawYf, rawYf, 1000.0f, (int32_t)ynd);   // PROBE 投毒\n')
    else:
        anchor = ("    const int64_t n  = a.n;\n"
                  "    const int64_t kk = a.k;\n"
                  "    const int64_t nq = qs1 - qs0;\n")
        assert txt.count(anchor) == 1, '找不到唯一的函数体首行锚点（%d）' % txt.count(anchor)
        txt = txt.replace(anchor, "    return true;   // PROBE 进臂标记（一个槽都不写）\n" + anchor)
    assert '\r\n' not in txt
    dst = os.path.join(PROBE, 'radius_probe_%s.cpp' % kind)
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    return dst


def compose_t(tag, kernel):
    """T 列（`SMALL_US = true` = 判题 µs 实例）。"""
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    old = '        RadiusRunRange<DD, FP16>(a);'
    assert drv.count(old) == 1, '驱动里 1 参调用不是恰好 1 处'
    drv = drv.replace(old, '        RadiusRunRange<DD, FP16, true>(a);')
    core = ab.SIM.extract_core(kernel)
    parts = ['// auto %s col=T' % tag, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             SORT_SHIM, 'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_%s_T.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_T.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s T' % tag)
    print('  编译 OK: %s_T.exe' % tag)
    return exe


def mkcase(n, m, d, k, r, dt, ign, half, px, py, name):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    rng = ab.np.random.default_rng(seed)
    gx = ab.cloud(rng, n, d, half)
    gy = gx.copy() if (ign and n == m) else ab.cloud(rng, m, d, half)
    return ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dt)


# (name, n, m, d, k, r, dt, ign, half, px, py, bns, 每档期望"进臂"?)
CASES = [
    ('f16-d3-n448-m75-k32', 448, 75, 3, 32, 100.0, 'f16', False, 4,
     [0, 448], [0, 38, 75], (1, 20, 40), (False, True, True)),
    ('f16-d2-n448-m30-k32', 448, 30, 2, 32, 100.0, 'f16', False, 4,
     [0, 224, 448], [0, 15, 30], (20, 40), (True, True)),
    # fp32 负对照：`if constexpr (FP16)` 为假 ⇒ 投毒行不存在，`PROBE` 必须与 `NEW` 逐字节同
    ('f32-d3-n448-m75-k32', 448, 75, 3, 32, 100.0, 'f32', False, 4,
     [0, 448], [0, 38, 75], (20, 40), (False, False)),
]
PAR, NEW = 'v2053-t6-combo', 'v2054-us4-ycast'
print('== µs4 机制真执行判定（进臂标记 + 投毒差分）==')
ex = {'PAR': compose_t('par', os.path.join(ROOT, 'ops', 'radius', PAR, 'op_kernel', 'radius.cpp')),
      'NEW': compose_t('new', os.path.join(ROOT, 'ops', 'radius', NEW, 'op_kernel', 'radius.cpp')),
      'PROBE': compose_t('probe', probe_kernel(NEW, 'poison')),
      'ENTER': compose_t('enter', probe_kernel(NEW, 'enter'))}

bad = 0
for (name, n, m, d, k, r, dt, ign, half, px, py, bns, want) in CASES:
    c = mkcase(n, m, d, k, r, dt, ign, half, px, py, name)
    for bn, expect in zip(bns, want):
        out = {}
        vec = {}
        for tag in ('PAR', 'NEW', 'PROBE', 'ENTER'):
            o = os.path.join(OUTD, '%s.%s.bn%d.txt' % (name, tag, bn))
            raw, err = ab.run(ex[tag], c, o, bn)
            if raw is None:
                print('  %-22s bn=%-2d %s 运行失败: %s' % (name, bn, tag, err))
                bad += 1
                break
            out[tag] = raw
            vec[tag] = ab.parse_stat(err).get('vec', -1)
        if len(out) != 4:
            continue
        nq = -(-m // bn)
        ncore = (m + bn - 1) // bn
        sem = out['NEW'] == out['PAR']              # 语义不动
        entered = out['ENTER'] != out['NEW']        # 函数真被调用过
        dvec = vec['PROBE'] - vec['NEW']            # 投毒行执行次数（Adds 计数）
        live = (dvec == ncore) and (out['PROBE'] != out['NEW']) if expect else (dvec == 0)
        ok = sem and (entered == expect) and live
        if not ok:
            bad += 1
        print('  %-22s bn=%-2d nq=%-2d 期望进臂=%-5s NEW==PAR:%-5s 进臂:% -5s Δvec=%-4d(期望%d) '
              '输出被投毒改变:%-5s  %s'
              % (name, bn, nq, expect, sem, entered, dvec, ncore if expect else 0,
                 out['PROBE'] != out['NEW'], 'OK' if ok else 'MISMATCH'))

print('')
print('RESULT: %s   （①NEW==PAR 逐字节；②PROBE 投毒必须让输出变 ⇔ 新分支真跑）'
      % ('PASS' if bad == 0 else 'FAIL'))
sys.exit(0 if bad == 0 else 1)
