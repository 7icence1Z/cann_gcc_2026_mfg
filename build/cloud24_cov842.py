# -*- coding: utf-8 -*-
"""cloud24_cov842 —— v842-chunkfill 的**分支覆盖 + 分块等价性 A/B 自比**（本机 shim，仅语义证据）

为什么需要它：`build/_suite_cells.py` 只说 "A==B: True"。**逐字节相同本身可能是零证据**
（AGENTS §8.5：先证明"那条分支真的跑了"）。本脚本做三件事，全部在同一台机器的 shim 上：

  ① **覆盖**：在 `RadiusCellExact` 入口注入探针，打印
       `C24 calls=`（Exact 被调用次数）、`hot=`（其中 `used > 512` 的次数 = 分块闸门为真的次数）、
       `max=`（见过最大的 `used`）、`chunks=`（分块循环体的**实际迭代次数**）。
     `hot > 0` 就说明闸门真的开过；`chunks > 0` 说明新代码真的执行过（不是死分支）。
  ② **等价性 A/B 自比（三个变体，同一份输入）**：
       NEW  = 包里的内核（CH=512）
       OFF  = 同一内核，闸门改成 `used > 0x40000000`（即**关掉分块路**，原路一字不改）
       CH64 = 同一内核，`CH` 512 → 64（**另一种切法**，8 倍块数）
     三者输出必须**逐字节相同**。若 NEW 与 OFF 相同、但 NEW 的实现机制不同（chunks>0），
     那就证明"分块"没有改变答案；CH64 再证一次"切法无关"。
  ③ 顺带打印 `ST3 cmp=/gmsk=` 与 `STAT vec=`：块数变化在这些计数上**必须**看得见
     （否则说明探针/替换没生效 —— 典型的假读数）。

**这不是性能证据。** 本机没有 NPU/CANN，shim 没有排序模型、没有 cycle。
所有 µs 一律 `[UNVERIFIED]`。

用法：python -X utf8 -B build/cloud24_cov842.py
日志：build/cloud24_cov842/cov842.log（UTF-8 + LF）；退出码 0 = 覆盖非零且三变体逐字节相同。
"""
import hashlib
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
OUTD = os.path.join(HERE, 'cloud24_cov842')
os.makedirs(OUTD, exist_ok=True)

PKG = os.path.join(ROOT, 'ops', 'radius', 'v842-chunkfill', 'op_kernel', 'radius.cpp')
SAB = os.path.join(ROOT, 'ops', 'radius', 'v842b-sabotage', 'op_kernel', 'radius.cpp')
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
GXX = r'C:\mingw64\bin\g++.exe'

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_cov.txt')

LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


# ---------------------------------------------------------------- 探针（只在 TU 里，不动任何仓内文件）
PROBE_HEAD = r'''
// ---- [cloud24_cov842] 探针：只注入到本次编译的 TU，仓库里的内核文件一个字节没动 ----
#include <cstdio>
static long long g_c24_calls = 0, g_c24_hot = 0, g_c24_chunks = 0, g_c24_max = 0;
static long long g_c24_rows = 0, g_c24_used = 0, g_c24_lanes = 0;
static void c24_probe(int used) {
    ++g_c24_calls;
    if (used > 512) { ++g_c24_hot; }
    if (used > g_c24_max) { g_c24_max = used; }
}
static void c24_row(int used) { ++g_c24_rows; g_c24_used += used; }
static void c24_chunk(int len) { ++g_c24_chunks; g_c24_lanes += len; }
struct C24Dump {
    ~C24Dump() {
        std::fprintf(stderr,
                     "C24 calls=%lld hot=%lld max=%lld chunks=%lld rows=%lld usedsum=%lld lanes=%lld\n",
                     g_c24_calls, g_c24_hot, g_c24_max, g_c24_chunks,
                     g_c24_rows, g_c24_used, g_c24_lanes);
    }
};
static C24Dump g_c24_dump;
'''

# 注入点 1：Exact 入口（`al` 那行在 v842 里唯一；分块路自己算的是 `alc`）
ANCHOR_ENTRY = "    const int al = (used+63)&~63;\n"
# 注入点 2：闸门内（= 真正走分块路的行；`count == a.k` 的行在闸门之前就 continue 了）
ANCHOR_GATE = "        if (used > 512 && (int)a.k <= 256) {\n"
# 注入点 3：分块循环体第一行（`len` 声明之后，好让探针拿到本块真实 lane 数）
ANCHOR_CHUNK = "                int len = used - off < CH ? used - off : CH;\n"
# 关掉分块路（把闸门变成恒假）
OFF_OLD = "if (used > 512 && (int)a.k <= 256) {"
OFF_NEW = "if (used > 0x40000000 && (int)a.k <= 256) {"
# 换一种切法
CH_OLD = "const int CH = 512;"
CH_64 = "const int CH = 64;"

EXE = {}


def compose(tag, subs=(), probe=False, kernel=PKG):
    """把内核拼成 TU 并编译。`subs` 是对 core 文本的替换，**只影响本次编译**。"""
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    if probe:
        assert core.count(ANCHOR_ENTRY) == 1, ('entry anchor', core.count(ANCHOR_ENTRY))
        assert core.count(ANCHOR_GATE) == 1, ('gate anchor', core.count(ANCHOR_GATE))
        assert core.count(ANCHOR_CHUNK) == 1, ('chunk anchor', core.count(ANCHOR_CHUNK))
        core = core.replace(ANCHOR_ENTRY, ANCHOR_ENTRY + "    c24_probe(used);\n", 1)
        core = core.replace(ANCHOR_GATE, ANCHOR_GATE + "            c24_row(used);\n", 1)
        core = core.replace(ANCHOR_CHUNK, ANCHOR_CHUNK + "                c24_chunk(len);\n", 1)
    for a, b in subs:
        assert core.count(a) == 1, ('sub anchor', a, core.count(a))
        core = core.replace(a, b, 1)
    parts = [
        '// 自动生成，勿手改（build/cloud24_cov842.py）  tag=%s' % tag,
        PROBE_HEAD, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    log('  编译 OK: %s' % os.path.basename(exe))
    return exe


def run(tag, case):
    r, e = ab.run(EXE[tag], case, os.path.join(OUTD, '%s.%s.txt' % (tag, 'out')))
    st = ab.parse_stat(e)          # STAT / GATE 行
    # ST2 / ST3 行 parse_stat 不认（它只吃 STAT / GATE）⇒ 这里补上（cmp/gmsk 是覆盖的旁证）
    for ln in (e or '').split('\n'):
        for pre in ('ST2 ', 'ST3 ', 'STAT ', 'GATE '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    if '=' in it:
                        k, v = it.split('=')
                        try:
                            st[k] = int(v)
                        except ValueError:
                            pass
    c24 = {}
    for ln in (e or '').split('\n'):
        if ln.startswith('C24 '):
            for it in ln[4:].split():
                k, v = it.split('=')
                c24[k] = int(v)
    return r, st, c24


def cmp_bytes(a, b):
    return ab.cmp_bytes(a, b)


# name, n, m, d, k, r, dtype, ign, same, half
CASES = [
    # ---- 与 build/_suite_cells.py 完全相同的 8 条（覆盖读数必须与门禁对得上）----
    ('cells-c4like-k64',      20000,  6000, 2, 64,  6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64',  20000,  6000, 2, 64,  2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',       16384,  6144, 2, 8,   6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',     24576,  6144, 2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32',   20000,  6000, 3, 32,  6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64',  61440,  5100, 3, 64,  6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2',   61440,  5100, 2, 32,  6.0, 'f16', False, False, 400),
    ('cells-ign-k16',         20000, 20000, 2, 16,  6.0, 'f32', True,  True,  400),
    # ---- 自造：专门把 used 顶到远大于 512，并且让"填满即停"真的发生 ----
    ('cov-c5-dense-k64',     61440,  5100, 2, 64, 30.0, 'f32', False, False, 400),  # 命中率高 ⇒ 首块大概率填满
    ('cov-c5-sparse-k64',    61440,  5100, 2, 64,  6.0, 'f32', False, False, 400),  # 命中稀疏 ⇒ 走完全部块
    ('cov-k256-fill',        61440,  5100, 2, 256, 30.0, 'f32', False, False, 400),  # 闸门内最大 k（k<=256）
    ('cov-d3-n65536-k64',    65536,  8192, 3, 64,  6.0, 'f32', False, False, 400),  # 更大的 n ⇒ 更大 used
    # ---- 反面对照：`build/_suite_vec.py` 的 29 条最大 m 只有 4097，`armWorth` 恒负 ⇒
    #      cells 臂根本不该被调用。这里实测 `calls == 0`，把"那个门禁对本包只证语义不证分支"钉死。
    ('vec-n257-d3-k32',      257,    97,  3, 32,  6.0, 'f32', False, False, 400),
    ('vec-fullk8-d2-n4097',  4097, 4097, 2, 8, 100.0, 'f32', False, True,  4),
    ('vec-ign-d2-n1025',     1025, 1025, 2, 16,  6.0, 'f32', True,  True,  400),
]


def main():
    log('=' * 108)
    log('[cloud24_cov842] v842-chunkfill 分支覆盖 + 分块等价性 A/B 自比（本机 shim；**不是性能证据**）')
    log('=' * 108)
    raw = io.open(PKG, 'rb').read()
    log('  被测内核  %s' % os.path.relpath(PKG, ROOT).replace('\\', '/'))
    log('           %6d B  md5 %s  CRLF %d' % (len(raw), hashlib.md5(raw).hexdigest().upper(),
                                               raw.count(b'\r\n')))
    EXE['NEW'] = compose('v842_NEW', (), True)
    EXE['OFF'] = compose('v842_OFF', ((OFF_OLD, OFF_NEW),), True)
    EXE['CH64'] = compose('v842_CH64', ((CH_OLD, CH_64),), True)
    log('')

    hdr = '%-22s %6s %5s %2s %4s | %5s %5s %5s | %6s %8s %7s | %6s | %s' % (
        'case', 'n', 'm', 'D', 'K', 'calls', 'hot', 'max',
        'rows', 'usedsum', 'lanes', 'lane%', 'NEW/OFF  NEW/CH64  OFF/CH64  chunkN/chunk64')
    log(hdr)
    log('-' * len(hdr))

    bad = 0
    hot_total = 0
    chunk_total = 0
    max_used = 0
    STATS = {}
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        rN, stN, cN = run('NEW', c)
        rO, stO, cO = run('OFF', c)
        rC, stC, cC = run('CH64', c)
        e1, e2, e3 = cmp_bytes(rO, rN), cmp_bytes(rC, rN), cmp_bytes(rC, rO)
        ok = (e1 == 'OK' and e2 == 'OK' and e3 == 'OK')
        if not ok:
            bad += 1
        hot_total += cN.get('hot', 0)
        chunk_total += cN.get('chunks', 0)
        STATS[name] = (stN, stO)
        if cN.get('max', 0) > max_used:
            max_used = cN.get('max', 0)
        # 一致性自检：关掉闸门的那一版**必须**一个块都不进；开了的必须进得去
        if cN.get('hot', 0) > 0 and cN.get('chunks', 0) == 0:
            log('  ⚠ %s：hot>0 但 chunks==0 ⇒ 探针注入点没对上，覆盖读数不可信' % name)
            bad += 1
        if cO.get('chunks', 0) != 0:
            log('  ⚠ %s：OFF 变体竟然进了分块路（chunks=%d）⇒ 替换没生效' % (name, cO['chunks']))
            bad += 1
        if cN.get('hot', 0) > 0 and cC.get('chunks', 0) <= cN.get('chunks', 0):
            log('  ⚠ %s：CH64 的块数（%d）没有多于 CH512（%d）⇒ 切法替换没生效'
                % (name, cC.get('chunks', 0), cN.get('chunks', 0)))
            bad += 1
        if name.startswith('vec-') and cN.get('calls', 0) != 0:
            log('  ⚠ %s：`_suite_vec.py` 档的用例竟然进了 cells 臂（calls=%d）⇒ 本文档的'
                '"vec 门禁只证语义"这句话是错的' % (name, cN['calls']))
            bad += 1
        lane_pct = (100.0 * cN.get('lanes', 0) / cN['usedsum']) if cN.get('usedsum', 0) else 0.0
        log('%-22s %6d %5d %2d %4d | %5d %5d %5d | %6d %8d %7d | %5.1f%% | %-8s %-8s %-8s %d/%d%s' % (
            name, n, m, d, k, cN.get('calls', 0), cN.get('hot', 0), cN.get('max', 0),
            cN.get('rows', 0), cN.get('usedsum', 0), cN.get('lanes', 0), lane_pct,
            e1, e2, e3, cN.get('chunks', 0), cC.get('chunks', 0),
            '' if ok else '   <<< 不一致'))
    log('')
    # ---------------- 第三段：反证包必须在**自己造的**用例上被抓住 ----------------
    SAB_CASES = ['cov-c5-sparse-k64', 'cells-c5like-f16-k64']
    log('反证包检测（`v842b-sabotage` = 每块窗口收窄 1 lane；预期**必须**被抓到）：')
    EXE['SAB'] = compose('v842_SAB', (), True, kernel=SAB)
    for nm in SAB_CASES:
        rec = [c for c in CASES if c[0] == nm][0]
        _nm, c = ab.case_of(rec[0], rec[1], rec[2], rec[3], rec[4], rec[5], ign=rec[7],
                            dtype=rec[6], seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                            same=rec[8], half=rec[9])
        rN, _sN, _cN = run('NEW', c)
        rS, _sS, cS = run('SAB', c)
        e = cmp_bytes(rN, rS)
        caught = (e != 'OK')
        log('  %-22s NEW vs SAB: %-24s %s（SAB 分块迭代 %d 次）'
            % (nm, e, '⇒ 抓到' if caught else '⇒ ⚠ 没抓到，本脚本的证据链断了', cS.get('chunks', 0)))
        if not caught:
            bad += 1
    log('')

    log('覆盖汇总：`used > 512` 的 Exact 调用共 %d 次；分块循环体共执行 %d 次'
        % (hot_total, chunk_total))
    log('  对照：OFF 变体的 chunks 必须恒 0（否则替换失败）；CH64 的 chunks 必须 > CH512 的'
        '（切法不同 ⇒ 块数不同 ⇒ 同样的答案）⇒ 这两条是本脚本自己的**假读数探测器**。')
    log('  `used` 最大见到 %d（> 4096 就该怀疑越界：`u.packed` 的 capacity 只有 4096）。'
        % max_used)
    for nm in ('cov-c5-dense-k64', 'cells-c5like-f16-k64'):
        sN, sO = STATS[nm]
        log('  计数旁证 %-22s cmp %d/%d  gmsk %d/%d  vec %d/%d  (NEW/OFF)'
            % (nm, sN.get('cmp', 0), sO.get('cmp', 0), sN.get('gmsk', 0), sO.get('gmsk', 0),
               sN.get('vec', 0), sO.get('vec', 0)))
    log('  计数为什么会有方向差异：命中提前填满的行 ⇒ 分块路少做几次 `CompareScalar`/`GatherMask`；'
        '填不满的行 ⇒ 同样的 lane 被切成更多次调用 ⇒ 计数变多。')
    log('  结构性工作量（**不是 µs**）：`usedsum` = 这些行按原路各自要处理的 lane 总量，'
        '`lanes` = 分块路实际处理的 lane 总量 ⇒ lane% 是"压实 + 向量算术 + 逐条读"')
    log('  这三块的结构保留比例。它是**上界收益**：每块还有固定开销（屏障、子张量设置、'
        'CompareScalar 的固定发射），没算进来。')
    log('RESULT: %s   (逐字节反例 %d 条 / %d 用例；覆盖 %d 次热调用)'
        % ('PASS' if bad == 0 and hot_total > 0 else 'FAIL', bad, len(CASES), hot_total))
    with io.open(os.path.join(OUTD, 'cov842.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0 if (bad == 0 and hot_total > 0) else 1


if __name__ == '__main__':
    sys.exit(main())
