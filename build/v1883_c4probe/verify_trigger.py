# -*- coding: utf-8 -*-
"""v1883-c4probe 的触发证明（新建脚本，不改任何既有 build 脚本 / 包）。

回答四个问题（全部在**本地 CPU 语义桩**上，`[UNVERIFIED]` 的时间/µs 一个都不给）：

  §2  c4 形状（n=20480, m=12000, D=2, fp32, k=64, bn=40 判题拓扑）上：
      - 父包 v1791 的 B 列 == A 列（标量链）⇒ 该形状确实进 cells 臂且父包语义对；
      - 探针 v1883 的 B 列 != A 列 ⇒ `RadiusCellGroup`（含 `RadiusCellExact`）真的被跳过了
        （故意 WA，只看时间）；
      - `a.o0[0]` 的首个输出 token != -999999 ⇒ 保活分支运行期不可达（零影响）。
  §3  `RadiusCellRows` 没被跳过 / 没被 DCE：`g_n_rows`、`g_n_yload` 与父包**逐值相同**且 > 0，
      探针 `g_n_grp == 0`、父包 `g_n_grp > 0`；且 `dcCalls == 6 * rows`（length=12000、slab=2048
      ⇒ 每调一次 Rows 恰 6 次 GM->UB DataCopy，与父包 Rows 段的次数完全一致）。
  §4  死码消除（**实测结论与下发时的假设相反，见包内 NOTES §4**）：探针 TU 的 `-O2` 汇编里
      `-999999` 命中 **0** 处 ⇒ 那句保活被**值域折叠成空**、运行期零成本（阴性对照的汇编只差 9 B）；
      真正的保障是 `size` 仍流进其后 `for (first=0; first<size; ...)` 达到带 GM 副作用的
      `RadiusCellGroup` ⇒ 必须求值 `RadiusCellRows`。最小模型三列（`NONE`/`KEEPALIVE`/`LIVEUSE`）
      把"什么时候真的会被删"钉死：只有 `LIVEUSE` 留下。
  §5  触发判据矩阵：8 个形状逐条验证"只有 c4 命中"，其余形状 `g_n_grp > 0`（回到 v1791 原路）。

用法: python -X utf8 -B build/v1883_c4probe/verify_trigger.py
退出码 0 = 全部断言通过。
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
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PARENT = os.path.join(ROOT, 'ops', 'radius', 'v1791-small-direct-gm', 'op_kernel', 'radius.cpp')
PROBE = os.path.join(ROOT, 'ops', 'radius', 'v1883-c4probe', 'op_kernel', 'radius.cpp')

GLOBALS = 'static long long g_n_rows = 0, g_n_yload = 0, g_n_grp = 0;\n'
DRV_PICK = '    FILE *o = fopen(argv[2], "wb");'
DRV_EXTRA = ('    fprintf(stderr, "ROWS rows=%lld yload=%lld grp=%lld\\n",\n'
             '            g_n_rows, g_n_yload, g_n_grp);\n')

FAIL = []
TOTAL = [0]
BN = 40   # 判题机拓扑：blockDim = 40


def note(ok, msg):
    TOTAL[0] += 1
    print(('  [OK  ] ' if ok else '  [FAIL] ') + msg)
    if not ok:
        FAIL.append(msg)


def instrument(core):
    """给三个函数入口打计数器（只改本次 TU 的临时副本，不动包）。"""
    pats = [
        ('const float cuts[3][16]) {\n    int found = 0;',
         'const float cuts[3][16]) {\n    ++g_n_rows;\n    int found = 0;', 'Rows 入口'),
        ('RadiusCellLoad<DD,FP16>(u, a.y, epoch+st, len);',
         '{ ++g_n_yload; RadiusCellLoad<DD,FP16>(u, a.y, epoch+st, len); }', 'Rows 的 y 载入'),
        ('int first, int nq) {\n    float lo[3]={}, hi[3]={};',
         'int first, int nq) {\n    ++g_n_grp;\n    float lo[3]={}, hi[3]={};', 'Group 入口'),
    ]
    for old, new, what in pats:
        assert core.count(old) == 1, '插桩点不唯一: %s (%d)' % (what, core.count(old))
        core = core.replace(old, new)
    return core


def compose(kernel, vec, tag, instr=False, sabotage=False, asm=False):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    if sabotage:
        old = ('                    if (size == -999999) { a.o0[0] = (int64_t)size; }\n'
               '                    continue;')
        assert core.count(old) == 1, '保活句没找到（阴性对照用）'
        core = core.replace(old, '                    continue;')
    if instr:
        core = instrument(core)
        assert drv.count(DRV_PICK) == 1
        drv = drv.replace(DRV_PICK, DRV_EXTRA + DRV_PICK)
    parts = [
        '// 自动生成，勿手改（build/v1883_c4probe/verify_trigger.py）  %s' % tag,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（不定义 RADIUS_HAVE_VEC）',
        GLOBALS if instr else '',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    if asm:
        s = os.path.join(OUTD, '_%s.s' % tag)
        p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-S', '-o', s, tu],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0:
            sys.stderr.write((p.stdout or '') + (p.stderr or ''))
            raise SystemExit('编译失败: %s' % tag)
        with io.open(s, encoding='utf-8', errors='replace') as f:
            return f.read()
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


def stat(err):
    d = {}
    for ln in err.split('\n'):
        for pre in ('GATE ', 'STAT ', 'ST2 ', 'ST3 ', 'ROWS '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    k, v = it.split('=')
                    d[k] = int(v)
    return d


def run(exe, case, tag):
    out = os.path.join(OUTD, '%s.%s.txt' % (tag, os.getpid()))
    raw, err = ab.run(exe, case, out, BN)
    if raw is None:
        raise SystemExit('运行失败 %s: %s' % (tag, err[:400]))
    return raw, stat(err)


def case_for(name, n, m, d, k, r, dt='f32', ign=False, same=False):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    nm, case = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                          same=same, half=400)
    assert nm == name
    return case


def diff_tokens(a, b):
    ta, tb = a.split(), b.split()
    if len(ta) != len(tb):
        return -1
    return sum(1 for x, y in zip(ta, tb) if x != y)


def main():
    print('== §1 落盘指纹 ==')
    for nm, p in (('v1791-small-direct-gm', PARENT), ('v1883-c4probe', PROBE)):
        raw = io.open(p, 'rb').read()
        import hashlib
        print('  %-22s %7d B  CRLF=%d  md5 %s'
              % (nm, len(raw), raw.count(b'\r\n'), hashlib.md5(raw).hexdigest().upper()))

    print('\n== §2 五列编译 ==')
    ex_A = compose(PROBE, False, 'probe_A')                      # 标量链 = 语义 oracle
    ex_Q = compose(PARENT, True, 'parent_B')                     # 父包 cells 臂
    ex_P = compose(PROBE, True, 'probe_B')                       # 探针 cells 臂
    ex_Qi = compose(PARENT, True, 'parent_Bi', instr=True)       # 父包 + 计数器
    ex_Pi = compose(PROBE, True, 'probe_Bi', instr=True)         # 探针 + 计数器

    c4 = case_for('c4-shape', 20480, 12000, 2, 64, 6.0)
    print('\n== §2 c4 形状：n=20480 m=12000 D=2 fp32 k=64 r=6.0 bn=40 ==')
    rawA, _ = run(ex_A, c4, 'A')
    rawQ, sQ = run(ex_Q, c4, 'Q')
    rawP, sP = run(ex_P, c4, 'P')
    _, sQi = run(ex_Qi, c4, 'Qi')
    _, sPi = run(ex_Pi, c4, 'Pi')

    note(rawQ == rawA, '父包 v1791 B 列 == A 列（该形状确实进 cells 臂，父包语义对）')
    nbad = diff_tokens(rawA, rawP)
    note(nbad > 0, '探针 B 列 != A 列（故意 WA：Group/Exact 被跳过；不一致 token = %d）' % nbad)
    first = rawP.split()[0].decode() if rawP.split() else None
    note(first != '-999999', 'o0[0] 首个 token = %s != -999999 ⇒ 保活分支运行期不可达' % first)

    print('\n== §3 RadiusCellRows 没被跳过 / DataCopy 与父包一致 ==')
    print('  父包: rows=%d yload=%d grp=%d dcCalls=%d cmp=%d gmsk=%d'
          % (sQi['rows'], sQi['yload'], sQi['grp'], sQ['dcCalls'], sQ['cmp'], sQ['gmsk']))
    print('  探针: rows=%d yload=%d grp=%d dcCalls=%d cmp=%d gmsk=%d'
          % (sPi['rows'], sPi['yload'], sPi['grp'], sP['dcCalls'], sP['cmp'], sP['gmsk']))
    note(sQi['grp'] > 0, '父包 g_n_grp = %d > 0（Group 真的在跑）' % sQi['grp'])
    note(sPi['grp'] == 0, '探针 g_n_grp = 0（Group/Exact 一次没跑）')
    note(sPi['rows'] > 0, '探针 g_n_rows = %d > 0（Rows 一次没被跳过）' % sPi['rows'])
    note(sPi['rows'] == sQi['rows'], 'Rows 调用次数与父包逐值相同（%d == %d）'
         % (sPi['rows'], sQi['rows']))
    want = 6 * sPi['rows']   # length=12000、slab=2048 ⇒ 6 个 slab；yload/gmsk 都是每 slab 一次
    note(sPi['yload'] == want and sQi['yload'] == want,
         'yload = %d == 6*rows（Rows 里每 slab 一次 y 载入，与父包逐值相同）' % sPi['yload'])
    note(sP['dcCalls'] == want,
         '探针 GM->UB DataCopy 调用数 = %d == 6*rows（每 slab 一次，Rows 段没被删）' % want)
    note(sQi['dcCalls'] == want + 10 * sPi['rows'],
         '父包的 DataCopy 数 = Rows 段 %d + Group 段 %d（每 cell 10 slab）'
         % (want, sQi['dcCalls'] - want))
    note(sP['gmsk'] == want,
         '探针 GatherMask 调用数 = %d == 6*rows（Rows 里每 slab 一次）' % sP['gmsk'])
    note(sP['cmp'] < sQ['cmp'],
         '探针 CompareScalar %d < 父包 %d（少掉的是 Group 的逐 slab 比较）' % (sP['cmp'], sQ['cmp']))

    print('\n== §4 死码消除（结论与下发时的假设不同，见 NOTES §4） ==')
    asmP = compose(PROBE, True, 'probe_B_asm', asm=True)
    asmS = compose(PROBE, True, 'probe_B_sabotage_asm', sabotage=True, asm=True)
    sP_path = os.path.join(OUTD, '_probe_B_asm.s')
    sS_path = os.path.join(OUTD, '_probe_B_sabotage_asm.s')
    kp = len(re.findall(r'999999', asmP))
    szp, szs = os.path.getsize(sP_path), os.path.getsize(sS_path)
    print('  INFO 探针 asm %d B、保活换裸 continue 的阴性对照 asm %d B（差 %d B）、'
          '`-999999` 命中 %d / %d 处'
          % (szp, szs, szs - szp, kp, len(re.findall(r'999999', asmS))))
    note(kp == 0, '实测：`-999999` 保活句在 `-O2` 下被**值域折叠成空**（%d 处）⇒ 运行期零成本，'
                  '但它**不是**真正的保障 ⇒ 见下面三条' % kp)
    note(abs(szs - szp) <= 64, '阴性对照与探针的汇编只差 %d B ⇒ 该句确实没有生成任何指令' % (szs - szp))
    with io.open(PROBE, encoding='utf-8') as f:
        core_src = f.read()
    i_keep = core_src.find('if (size == -999999)')
    i_loop = core_src.find('for (int first=0; first<size; first+=512)')
    note(0 <= i_keep < i_loop,
         '结构保障：`size` 仍流进其后的 `for (first=0; first<size; ...)` 循环上界，'
         '而循环体是 `RadiusCellGroup`（内含 GM 写）⇒ `RadiusCellRows` 的返回值**必然被求值**')

    mdl = os.path.join(OUTD, '_dce_model.cpp')
    with io.open(mdl, 'w', encoding='utf-8', newline='\n') as f:
        f.write('''#include <cstdio>
static int ub[8192];                       // 伪 UB：除了 work 没人写（同 u.rows）
static long long gm[8];                    // 伪 GM
__attribute__((noinline)) static int work(int n) {   // 同 RadiusCellRows：只写本地、返回个数
    int found = 0;
    for (int i = 0; i < n; ++i) { ub[found++] = i * 3 + 1; }
    return found;
}
static void group(int first, int cnt) { gm[1] += first + cnt; }   // 同 RadiusCellGroup：有 GM 副作用
int main(int argc, char **) {
    int n = 4096 + (argc & 7);             // 有界但非常量 ⇒ 同 length <= 65536
    int size = work(n);
#if defined(KEEPALIVE)
    if (size == -999999) { gm[0] = size; } // 下发的保活形态
#elif defined(LIVEUSE)
    for (int first = 0; first < size; first += 512) { group(first, size - first < 512 ? size - first : 512); }
#else
    (void)size;                            // 返回值真的没人要
#endif
    printf("%lld\\n", gm[1]);
    return 0;
}
''')
    got = {}
    for var in ('NONE', 'KEEPALIVE', 'LIVEUSE'):
        s = os.path.join(OUTD, '_dce_model_%s.s' % var)
        p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-S', '-o', s, '-D' + var, mdl],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        assert p.returncode == 0, p.stderr
        txt = io.open(s, encoding='utf-8', errors='replace').read()
        got[var] = len(re.findall(r'call\s+_ZL4work', txt))
        print('  INFO 模型 %-9s: call work = %d' % (var, got[var]))
    note(got['NONE'] == 0, '模型 NONE：返回值没人要 ⇒ `-O2` 把 work 整段删掉（DCE 是真的）')
    note(got['KEEPALIVE'] == 0, '模型 KEEPALIVE：仅加 `size == -999999` 仍被删 ⇒ **保活句单独不够**')
    note(got['LIVEUSE'] > 0, '模型 LIVEUSE：`size` 流进带副作用的循环上界 ⇒ work 留下 '
                             '（本包靠的就是这条结构）')

    print('\n== §5 触发判据矩阵（只有 c4 命中） ==')
    #  name                    n      m      d  k   r     dtype ign  same  trig
    MAT = [
        ('c4',                 20480, 12000, 2, 64, 6.0, 'f32', False, False, True),
        ('m<10000',            16384,  9999, 2, 64, 6.0, 'f32', False, False, False),
        ('n<16384',            16383, 12000, 2, 64, 6.0, 'f32', False, False, False),
        ('k<64',               20480, 12000, 2, 32, 6.0, 'f32', False, False, False),
        ('D=3',                20480, 12000, 3, 64, 6.0, 'f32', False, False, False),
        ('fp16',               20480, 12000, 2, 64, 6.0, 'f16', False, False, False),
        ('ign k16 (cells 套件)', 20000, 20000, 2, 16, 6.0, 'f32', True, True, False),
        ('c5like f16 d3',      61440,  5100, 3, 64, 6.0, 'f16', False, False, False),
    ]
    for nm, n, m, d, k, r, dt, ign, same, trig in MAT:
        cc = case_for('mat-' + nm, n, m, d, k, r, dt=dt, ign=ign, same=same)
        _, st = run(ex_Pi, cc, 'mat_' + re.sub(r'[^A-Za-z0-9]+', '_', nm))
        got = (st.get('grp', -1) == 0 and st.get('rows', 0) > 0)
        note(got == trig, '%-20s rows=%-4d grp=%-4d ⇒ 触发=%-5s（预期 %s）'
             % (nm, st.get('rows', -1), st.get('grp', -1), got, trig))

    print('')
    print('RESULT: %s   (%d 条断言，失败 %d 条)' % ('PASS' if not FAIL else 'FAIL', TOTAL[0], len(FAIL)))
    for m in FAIL:
        print('  - ' + m)
    return 0 if not FAIL else 1


sys.exit(main())
