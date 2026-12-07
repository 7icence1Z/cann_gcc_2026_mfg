# -*- coding: utf-8 -*-
"""v1940-grand-combo 专属回归 ③：**入口直通（v1933 那块）真编译 + 真执行 + golden 对拍**。

## 为什么非要另造一个脚本（常设五门 + 另两个专项门禁都覆盖不到它）
`ab2dt.extract_core()` 只抽 `[CORE-BEGIN]..[CORE-END]`，而 v1933 改的全部内容都在
**CORE-END 之后**（`KernelRadius` 类之后的 `radius<DT_X, SMALL_US>` 入口）。
⇒ 五门 29/29、cells 8/8、seg 13/13、v1930 专项、v1931 专项**全绿也一次没编译过入口**。
所以 v1933 当时只能给"静态 + 算术"证据，入口段标注 `[UNVERIFIED]`。

本脚本把入口段**真的拼进 TU 并真的调用 `radius<DT, true>(...)`**（不是抽一段、不是打桩替换），
于是三件事第一次变成可判：
  A. **编译**：`KernelRadius` + 入口模板在本地 g++ 下 rc=0（含 `DataCopyPad(48 B)`、`MTE2_S` 事件、
     12 条 `tilUb.GetValue`、`if constexpr (sizeof(DT_X)==2u)` 四条 `RadiusSmallDirect` 特化）；
  B. **执行**：入口三个出口各埋一个计数器（内存注入，不落盘、不改包内文件）——
     `fast`（快路 `if (hit) return`）/ `fallback`（落回 `KernelRadius`）/ `nq0`（本核零查询）；
  C. **语义**：输出与 `tools/radius_ref.py` 的 golden **逐 token 全等**（单批口径 `full-none-global-scan`），
     并且 `fast + nq0 == bn`（全部核要么快路兑现、要么按契约零写），`fallback == 0`。
     负对照：`td.spin = 1` ⇒ `fastOK` 必假 ⇒ **必须** `fast == 0 ∧ fallback == bn`，且输出仍与 golden 全等
     （证明①闸是真闸，②落回原路完好——顺带把 v1923 那条 `ReadTiling` 慢路也真跑了一遍）。

## 本机做不了的部分（老实说）
* 没有 NPU / CANN ⇒ 这仍是**语义**证据，不给 µs，也不证 `MTE2_S` 事件在真机上的时序；
* shim 的 `HardEvent` 枚举缺 `MTE2_S`，本脚本**只在内存里**给桩补一个枚举名（`MTE2_S = 9`），
  桩语义不变（`SetFlag/WaitFlag` 只计数）；包内文件一个字节没动。

用法：
    $env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'; python -X utf8 -B build\\v1940_combo\\test_v1940_entry.py
"""
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
PKG = 'v1940-grand-combo'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
TILHDR = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius_tiling.h')
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, '_out_entry')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

CELL_ONE = 'full-none-global-scan'
# ignore_same_index = 1 的口径：题面 L254+L279 的"全局号 j==i 剔除" ⇒ excl='global'。
#   ⚠️ 这里**不能**复用 CELL_ONE（excl='none'）：那样 golden 会把 j==i 当候选、而内核按契约剔除，
#   读数会假报 86 槽差异（本脚本第一版就踩了这个，且 fast/fallback 两侧读数完全相同 ⇒ 一眼看出
#   差异不在入口段而在 golden 口径）。
CELL_IGN = 'closed-global-global-scan'

# ---------------------------------------------------------------- 桩外挂（只在内存里）
PROLOGUE = r'''
// ---- [v1940_combo] 本地桩外挂：真机由 CANN 头提供，本地由这一小段补 ----
#ifndef GM_ADDR
#define GM_ADDR void*
#endif
#ifndef __global__
#define __global__
#endif
#define KERNEL_TASK_TYPE_DEFAULT(x) ((void)0)
#define REGISTER_TILING_DEFAULT(T) ((void)0)
static int64_t g_v1940_bn = 1;
static int64_t g_v1940_bid = 0;
static long long g_v1940_fast = 0, g_v1940_fallback = 0, g_v1940_nq0 = 0;
namespace AscendC {
inline int64_t GetBlockNum() { return g_v1940_bn; }
inline int64_t GetBlockIdx() { return g_v1940_bid; }
}  // namespace AscendC
'''

# (锚点, 注入代码)：'before' 语义
PATCHES = [
    ('                        return;   // 快路兑现',
     '                        ++g_v1940_fast;', 'fast 出口'),
    ('    RadiusTilingData tiling_data;',
     '    ++g_v1940_fallback;', '落回原路'),
    ('                    return;   // 与 Process() 快路 q0>=q1 的 return 同义',
     '                    ++g_v1940_nq0;', 'nq<=0 出口'),
]


def patch_tail(tail):
    for (anchor, code, what) in PATCHES:
        n = tail.count(anchor)
        if n != 1:
            raise SystemExit('插桩锚点不唯一（%s）：%r x%d' % (what, anchor[:40], n))
        i = tail.index(anchor)
        tail = tail[:i] + code + '\n' + tail[i:]
    return tail


def compose():
    with io.open(KERNEL, encoding='utf-8') as f:
        src = f.read()
    if ab.SIM.BEGIN not in src or ab.SIM.END not in src:
        raise SystemExit('找不到 CORE 段标记')
    core = src.split(ab.SIM.BEGIN, 1)[1].split(ab.SIM.END, 1)[0]
    tail = src.split(ab.SIM.END, 1)[1]          # ★ 入口段：CORE-END 之后到 EOF，逐字不删
    assert 'KernelRadius' in tail and 'template <typename DT_X, bool SMALL_US>' in tail
    # 匿名 namespace 的 `{` 在 CORE-BEGIN 之前（那一行不进 TU），所以尾部这条 `}` 必须剪掉，
    # 否则 TU 多一个 `}`（g++ 报 "expected declaration before '}'"）。除此之外尾部逐字保留。
    tail = tail.lstrip('\n')
    assert tail.startswith('}  // namespace'), repr(tail[:40])
    tail = tail.split('\n', 1)[1]
    tail = patch_tail(tail)
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    if 'MTE2_S' not in shim:
        # 桩的 HardEvent 枚举没有 MTE2_S（真机有这个事件）；只补一个枚举名，语义不变
        if 'MTE3_S = 8 };' not in shim:
            raise SystemExit('桩的 HardEvent 枚举形态变了，需人工核')
        shim = shim.replace('MTE3_S = 8 };', 'MTE3_S = 8, MTE2_S = 9 };')
    with io.open(TILHDR, encoding='utf-8') as f:
        tilhdr = f.read()
    with io.open(os.path.join(HERE, 'drv_entry.cpp'), encoding='utf-8') as f:
        drv = f.read()
    parts = [
        '// 自动生成，勿手改（build/v1940_combo/test_v1940_entry.py）  %s  ENTRY' % PKG,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        PROLOGUE,
        tilhdr,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, tail, drv,
    ]
    tu = os.path.join(OUTD, '_tu_entry.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_entry.exe')
    p = ab.subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: 入口 TU')
    return exe, tu


# name, n, m, d, k, r, dt, ign, half, bn, expect(fast|nofast)
CASES = [
    ('e-f32-d2-k8-n256',      256,   8, 2,  8, 0.126, 'f32', False, 400, 20, 'fast'),
    ('e-f32-d2-k32-c1like',  2048,  75, 2, 32, 2.0,   'f32', False,   4, 20, 'fast'),
    ('e-f16-d2-k64-c7like',  2048,  75, 2, 64, 6.0,   'f16', False, 400, 20, 'fast'),
    ('e-f32-d3-k16',         2048,  75, 3, 16, 1.0,   'f32', False,   4, 20, 'fast'),
    ('e-f16-d3-k32-m40',     1024,  40, 3, 32, 2.0,   'f16', False,   4, 40, 'fast'),
    ('e-ign-same-n256',       256, 256, 2,  8, 2.0,   'f32', True,    4, 20, 'fast'),
    ('e-n64-bn20',             64,   8, 2, 64, 2.0,   'f32', False,   4, 20, 'fast'),
    ('e-n2048-m75-bn40',     2048,  75, 2,  8, 0.126, 'f32', False,   4, 40, 'fast'),
    ('e-m1-bn40',            2048,   1, 2,  8, 2.0,   'f32', False,   4, 40, 'fast'),
    ('e-dense-fill',          512,  40, 2,  8, 100.0, 'f32', False,   4, 20, 'fast'),
    ('e-n6400-over-gate',      6400,  40, 2, 32, 2.0,   'f32', False,   4, 40, 'nofast'),
]


def main():
    print('== v1940 入口直通专项：%s   (%d 个用例 × {spin=0, spin=1} × bn)' % (PKG, len(CASES)))
    exe, tu = compose()
    print('  编译 OK（入口段首次拿到 rc=0）：%s' % os.path.basename(exe))

    bad = 0
    ngroups = 0
    for (name, n, m, d, k, r, dt, ign, half, bn, expect) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        rng = ab.np.random.default_rng(seed)
        gx = ab.cloud(rng, n, d, half)
        gy = gx.copy() if (ign and n == m) else ab.cloud(rng, m, d, half)
        c = ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=ign, dtype=dt)
        cell = CELL_IGN if ign else CELL_ONE
        gold = ab.REF.golden(c, cell)
        for spin in (0, 1):
            ngroups += 1
            o = os.path.join(OUTD, '%s.%s.bn%d.spin%d.txt' % (PKG, name, bn, spin))
            raw, err = ab.run(exe, c, o, bn, 0, spin)
            tag = '%-24s bn=%-2d spin=%d' % (name, bn, spin)
            if raw is None:
                print('  %s 运行失败 %s' % (tag, err))
                bad += 1
                continue
            cnt = {}
            for ln in (err or '').split('\n'):
                if ln.startswith('ENTRY '):
                    for it in ln[len('ENTRY '):].split():
                        kk, vv = it.split('=')
                        cnt[kk] = int(vv)
            got = ab.REF.load_out(o)
            msg = []
            good = True
            if got.shape != gold.shape or not bool((got == gold).all()):
                nd = int((got != gold).sum()) if got.shape == gold.shape else -1
                msg.append('golden 差 %d 槽' % nd)
                good = False
            fast, fb, nq0 = cnt.get('fast', -1), cnt.get('fallback', -1), cnt.get('nq0', -1)
            if spin == 1:
                # 负对照：闸必须挡住，落回原路必须逐核都跑
                if fast != 0 or fb != bn:
                    msg.append('负对照 %d/%d 应 0/%d' % (fast, fb, bn))
                    good = False
            elif expect == 'fast':
                if not (fast + nq0 == bn and fb == 0):
                    msg.append('快路 %d+nq0 %d != bn %d 或 fallback %d != 0' % (fast, nq0, bn, fb))
                    good = False
            else:
                if fast != 0 or fb != bn:
                    msg.append('应全落回 %d/%d' % (fast, fb))
                    good = False
            # 结构性计数：每核 1 次 48 B tiling DMA + ≥12 条 UB 标量读
            if cnt.get('mte2', -1) < bn or cnt.get('get', -1) < 12 * bn:
                msg.append('mte2/get=%d/%d < %d/%d' % (cnt.get('mte2', -1), cnt.get('get', -1), bn, 12 * bn))
                good = False
            print('  %s %-5s fast=%2d fallback=%2d nq0=%2d mte2=%3d get=%4d  %s'
                  % (tag, 'OK' if good else 'FAIL', fast, fb, nq0,
                     cnt.get('mte2', -1), cnt.get('get', -1),
                     '' if good else ('<<< ' + '; '.join(msg))))
            if not good:
                bad += 1

    print('')
    print('  （fast=快路兑现核数 / fallback=落回 KernelRadius 的核数 / nq0=按契约零写的核数）')
    print('  （golden 口径 = %s / ignore_same 时 %s；输出 int64 ⇒ 逐 token 全等 = 逐字节全等）'
          % (CELL_ONE, CELL_IGN))
    print('RESULT: %s   (%d 条断言组不一致 / 共 %d 组)'
          % ('PASS' if bad == 0 else 'FAIL', bad, ngroups))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
